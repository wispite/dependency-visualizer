import json
import re
import urllib.request
import xml.etree.ElementTree as element_tree

from functools import cmp_to_key
from urllib.parse import quote


def download_text(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "DependencyVisualizer/1.0"}
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read().decode("utf-8")


def get_package_base_address(repository_url):
    service_index = json.loads(download_text(repository_url))

    for resource in service_index.get("resources", []):
        resource_type = resource.get("@type", "")

        if resource_type.startswith("PackageBaseAddress/3.0.0"):
            return resource["@id"]

    raise ValueError(
        "NuGet repository does not provide PackageBaseAddress"
    )


def get_package_versions(base_address, package_id):
    package_name = quote(package_id.lower(), safe=".-")
    url = f"{base_address.rstrip('/')}/{package_name}/index.json"

    data = json.loads(download_text(url))
    return data.get("versions", [])


def parse_version(version):
    version = version.split("+", 1)[0].lower()

    match = re.fullmatch(
        r"(\d+(?:\.\d+){0,3})(?:-([0-9a-z.-]+))?",
        version
    )

    if not match:
        raise ValueError(f"Unsupported NuGet version: {version}")

    numbers = tuple(
        int(part) for part in match.group(1).split(".")
    )
    numbers += (0,) * (4 - len(numbers))

    prerelease = match.group(2)

    if prerelease is not None:
        prerelease = prerelease.split(".")

    return numbers, prerelease


def _compare_numbers(first, second):
    return (first > second) - (first < second)


def _compare_prerelease_identifier(first, second):
    if first == second:
        return 0

    first_numeric = first.isdigit()
    second_numeric = second.isdigit()

    if first_numeric and second_numeric:
        return _compare_numbers(int(first), int(second))

    if first_numeric:
        return -1

    if second_numeric:
        return 1

    return _compare_numbers(first, second)


def _compare_prerelease(first, second):
    if first is None and second is None:
        return 0

    if first is None:
        return 1

    if second is None:
        return -1

    for first_part, second_part in zip(first, second):
        result = _compare_prerelease_identifier(
            first_part,
            second_part
        )

        if result:
            return result

    return _compare_numbers(len(first), len(second))


def compare_versions(first, second):
    first_numbers, first_pre = parse_version(first)
    second_numbers, second_pre = parse_version(second)

    result = _compare_numbers(first_numbers, second_numbers)

    if result:
        return result

    return _compare_prerelease(first_pre, second_pre)


def _is_unbounded_range(version_range):
    return not version_range or version_range == "Not specified"


def _parse_range_bounds(version_range):
    if not version_range.endswith(("]", ")")):
        raise ValueError(
            f"Invalid NuGet version range: {version_range}"
        )

    content = version_range[1:-1]

    if "," not in content:
        return None, content.strip()

    lower, upper = content.split(",", 1)
    return lower.strip(), upper.strip()


def _is_exact_range(version_range):
    return (
        version_range.startswith("[")
        and version_range.endswith("]")
        and "," not in version_range
    )


def _satisfies_lower_bound(version, lower, inclusive):
    if not lower:
        return True

    result = compare_versions(version, lower)
    return result > 0 or (result == 0 and inclusive)


def _satisfies_upper_bound(version, upper, inclusive):
    if not upper:
        return True

    result = compare_versions(version, upper)
    return result < 0 or (result == 0 and inclusive)


def _satisfies_interval(version, version_range):
    lower, upper = _parse_range_bounds(version_range)

    lower_inclusive = version_range.startswith("[")
    upper_inclusive = version_range.endswith("]")

    return (
        _satisfies_lower_bound(
            version, lower, lower_inclusive
        )
        and
        _satisfies_upper_bound(
            version, upper, upper_inclusive
        )
    )


def version_satisfies(version, version_range):
    version_range = version_range.strip()

    if _is_unbounded_range(version_range):
        return True

    if version_range.startswith(("[", "(")):
        if _is_exact_range(version_range):
            _, exact_version = _parse_range_bounds(version_range)
            return compare_versions(version, exact_version) == 0

        return _satisfies_interval(version, version_range)

    return compare_versions(version, version_range) >= 0


def _is_prerelease(version):
    return "-" in version


def _matches_version_range(version, version_range, allow_prerelease):
    if not allow_prerelease and _is_prerelease(version):
        return False

    return version_satisfies(version, version_range)


def _collect_matching_versions(versions, version_range):
    allow_prerelease = (
        "-" in version_range
        and version_range != "Not specified"
    )

    candidates = []

    for version in versions:
        try:
            if _matches_version_range(
                version,
                version_range,
                allow_prerelease
            ):
                candidates.append(version)

        except ValueError:
            continue

    return candidates


def resolve_dependency_version(
    base_address,
    package_id,
    version_range
):
    versions = get_package_versions(base_address, package_id)

    if not versions:
        raise ValueError(
            f"No published versions found for package {package_id}"
        )

    candidates = _collect_matching_versions(
        versions,
        version_range
    )

    if not candidates:
        raise ValueError(
            f"No version of {package_id} satisfies "
            f"the range {version_range}"
        )

    candidates.sort(key=cmp_to_key(compare_versions))
    return candidates[0]


def _local_name(element):
    return element.tag.split("}")[-1]


def _find_child(element, name):
    for child in element:
        if _local_name(child) == name:
            return child

    return None


def _make_dependency(dependency, framework):
    dependency_id = dependency.get("id")

    if not dependency_id:
        return None

    return {
        "id": dependency_id,
        "version": dependency.get("version", "Not specified"),
        "framework": framework
    }


def _parse_dependency_group(group):
    framework = group.get("targetFramework", "All")
    dependencies = []

    for element in group:
        if _local_name(element) != "dependency":
            continue

        dependency = _make_dependency(element, framework)

        if dependency:
            dependencies.append(dependency)

    return dependencies


def _parse_dependencies(dependencies_element):
    dependencies = []

    for element in dependencies_element:
        tag_name = _local_name(element)

        if tag_name == "dependency":
            dependency = _make_dependency(element, "All")

            if dependency:
                dependencies.append(dependency)

        elif tag_name == "group":
            dependencies.extend(
                _parse_dependency_group(element)
            )

    return dependencies


def get_direct_dependencies(repository_url, package_id, version):
    base_address = get_package_base_address(repository_url)

    package_name = quote(package_id.lower(), safe=".-")
    package_version = quote(
        version.split("+", 1)[0].lower(),
        safe=".-"
    )

    nuspec_url = (
        f"{base_address.rstrip('/')}/"
        f"{package_name}/{package_version}/"
        f"{package_name}.nuspec"
    )

    nuspec_content = download_text(nuspec_url)
    root = element_tree.fromstring(nuspec_content)

    metadata = _find_child(root, "metadata")

    if metadata is None:
        raise ValueError(
            "Invalid NuGet package manifest: metadata not found"
        )

    dependencies_element = _find_child(metadata, "dependencies")

    if dependencies_element is None:
        return []

    return _parse_dependencies(dependencies_element)