
import json
import re
from pathlib import Path


def validate_package_name(package):
    if not isinstance(package, str) or not re.fullmatch(r"[A-Z]+", package):
        raise ValueError(
            f"Invalid package name: {package}. Use uppercase Latin letters."
        )


def validate_dependencies(package, dependencies):
    if not isinstance(dependencies, list):
        raise ValueError(
            f"Dependencies of package {package} must be a list"
        )

    for dependency in dependencies:
        if not isinstance(dependency, str) or not re.fullmatch(
            r"[A-Z]+", dependency
        ):
            raise ValueError(
                f"Invalid dependency name in package {package}"
            )


def validate_repository_references(repository):
    for package, dependencies in repository.items():
        for dependency in dependencies:
            if dependency not in repository:
                raise ValueError(
                    f"Package {dependency} is referenced by {package}, "
                    "but is not described in the repository"
                )


def validate_repository(repository):
    if not isinstance(repository, dict):
        raise ValueError("Test repository must contain a JSON object")

    for package, dependencies in repository.items():
        validate_package_name(package)
        validate_dependencies(package, dependencies)

    validate_repository_references(repository)


def load_test_repository(file_path):
    path = Path(file_path)

    with path.open("r", encoding="utf-8") as file:
        repository = json.load(file)

    validate_repository(repository)
    return repository


def find_cycle(stack, dependency):
    current_path = [package for package, _ in stack]
    cycle_start = current_path.index(dependency)
    return current_path[cycle_start:] + [dependency]




def build_dependency_graph(root_package, get_dependencies):
    graph = {root_package: []}
    visited = {root_package}
    active = {root_package}
    cycles = []

    stack = [
        (root_package, iter(get_dependencies(root_package)))
    ]

    while stack:
        current_package, dependencies_iterator = stack[-1]

        try:
            dependency = next(dependencies_iterator)
        except StopIteration:
            active.remove(current_package)
            stack.pop()
            continue

        graph[current_package].append(dependency)

        if dependency in active:
            cycles.append(find_cycle(stack, dependency))
            continue

        if dependency in visited:
            continue

        visited.add(dependency)
        active.add(dependency)
        graph[dependency] = []

        stack.append(
            (dependency, iter(get_dependencies(dependency)))
        )

    return graph, cycles
