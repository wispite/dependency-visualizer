import json
import re
import urllib.request
import xml.etree.ElementTree as et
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

    url = (
        f"{base_address.rstrip('/')}/"
        f"{package_name}/index.json"
    )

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

    numbers = numbers + (0,) * (4 - len(numbers))

    prerelease = match.group(2)

    if prerelease is not None:
        prerelease = prerelease.split(".")

    return numbers, prerelease

def compare_version_parts(first_part, second_part):
    first_numeric = first_part.isdigit()
    second_numeric = second_part.isdigit()

    if first_numeric and second_numeric:
        first_value = int(first_part)
        second_value = int(second_part)
        return (first_value > second_value) - (
            first_value < second_value
        )

    if first_numeric != second_numeric:
        return -1 if first_numeric else 1

    return (first_part > second_part) - (
        first_part < second_part
    )


def compare_prerelease(first_pre, second_pre):
    for first_part, second_part in zip(first_pre, second_pre):
        if first_part != second_part:
            return compare_version_parts(first_part, second_part)

    return (len(first_pre) > len(second_pre)) - (
        len(first_pre) < len(second_pre)
    )

def compare_versions(first, second):
    first_numbers, first_pre = parse_version(first)
    second_numbers, second_pre = parse_version(second)

    if first_numbers != second_numbers:
        return (first_numbers > second_numbers) - (
            first_numbers < second_numbers
        )

    if first_pre is None:
        return 0 if second_pre is None else 1

    if second_pre is None:
        return -1

    return compare_prerelease(first_pre, second_pre)


def version_satisfies(version, version_range):
    version_range = version_range.strip()

    if not version_range or version_range == "Not specified":
        return True

    if version_range.startswith(("[", "(")):
        if not version_range.endswith(("]", ")")):
            raise ValueError(
                f"Invalid NuGet version range: {version_range}"
            )

        return version_in_range(version, version_range)

    return compare_versions(version, version_range) >= 0


def get_matching_versions(versions, version_range):
    allow_prerelease = (
        "-" in version_range
        and version_range != "Not specified"
    )

    candidates = []

    for version in versions:
        if not allow_prerelease and "-" in version:
            continue

        try:
            if version_satisfies(version, version_range):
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

    candidates = get_matching_versions(versions, version_range)

    if not candidates:
        raise ValueError(
            f"No version of {package_id} satisfies "
            f"the range {version_range}"
        )

    candidates.sort(key=cmp_to_key(compare_versions))
    return candidates[0]



def check_lower_bound(version, lower, inclusive):
    if not lower:
        return True

    result = compare_versions(version, lower)
    return result > 0 or (result == 0 and inclusive)


def check_upper_bound(version, upper, inclusive):
    if not upper:
        return True

    result = compare_versions(version, upper)
    return result < 0 or (result == 0 and inclusive)


def version_in_range(version, version_range):
    content = version_range[1:-1]

    if "," not in content:
        if version_range != f"[{content}]":
            return False

        return compare_versions(version, content.strip()) == 0

    lower, upper = content.split(",", 1)

    return (
        check_lower_bound(
            version, lower.strip(), version_range[0] == "["
        )
        and check_upper_bound(
            version, upper.strip(), version_range[-1] == "]"
        )
    )


def find_child(element, name):
    for child in element:
        if child.tag.split("}")[-1] == name:
            return child
    return None


def parse_dependency_element(element, framework):
    dependency_id = element.get("id")

    if not dependency_id:
        return None

    return {
        "id": dependency_id,
        "version": element.get("version", "Not specified"),
        "framework": framework
    }


def parse_dependency_group(group):
    framework = group.get("targetFramework", "All")
    dependencies = []

    for element in group:
        if element.tag.split("}")[-1] != "dependency":
            continue

        dependency = parse_dependency_element(element, framework)

        if dependency:
            dependencies.append(dependency)

    return dependencies


def parse_dependencies(dependencies_element):
    dependencies = []

    for element in dependencies_element:
        tag_name = element.tag.split("}")[-1]

        if tag_name == "dependency":
            dependency = parse_dependency_element(element, "All")

            if dependency:
                dependencies.append(dependency)

        elif tag_name == "group":
            dependencies.extend(parse_dependency_group(element))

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

    root = et.fromstring(download_text(nuspec_url))
    metadata = find_child(root, "metadata")

    if metadata is None:
        raise ValueError(
            "Invalid NuGet package manifest: metadata not found"
        )

    dependencies_element = find_child(metadata, "dependencies")

    if dependencies_element is None:
        return []

    return parse_dependencies(dependencies_element)
