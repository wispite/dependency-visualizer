
import json
import urllib.error
import urllib.request
import xml.etree.ElementTree as et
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

    raise ValueError("NuGet repository does not provide PackageBaseAddress")


def find_child(element, name):
    for child in element:
        if child.tag.split("}")[-1] == name:
            return child
    return None


def get_dependency(element, framework):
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

        dependency = get_dependency(element, framework)

        if dependency:
            dependencies.append(dependency)

    return dependencies


def parse_dependencies(dependencies_element):
    dependencies = []

    for element in dependencies_element:
        tag_name = element.tag.split("}")[-1]

        if tag_name == "dependency":
            dependency = get_dependency(element, "All")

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
        raise ValueError("Invalid NuGet package manifest: metadata not found")

    dependencies_element = find_child(metadata, "dependencies")

    if dependencies_element is None:
        return []

    return parse_dependencies(dependencies_element)
