
import json
import re
from pathlib import Path
from dataclasses import dataclass


PACKAGE_PATTERN = re.compile(r"[A-Z]+")


def _validate_package_name(package):
    if not isinstance(package, str) or not PACKAGE_PATTERN.fullmatch(package):
        raise ValueError(
            f"Invalid package name: {package}. "
            "Use uppercase Latin letters."
        )


def _validate_dependencies(package, dependencies):
    if not isinstance(dependencies, list):
        raise ValueError(
            f"Dependencies of package {package} must be a list"
        )

    for dependency in dependencies:
        _validate_package_name(dependency)


def _validate_repository_references(repository):
    for package, dependencies in repository.items():
        for dependency in dependencies:
            if dependency not in repository:
                raise ValueError(
                    f"Package {dependency} is referenced by {package}, "
                    "but is not described in the repository"
                )


def load_test_repository(file_path):
    path = Path(file_path)

    with path.open("r", encoding="utf-8") as file:
        repository = json.load(file)

    if not isinstance(repository, dict):
        raise ValueError("Test repository must contain a JSON object")

    for package, dependencies in repository.items():
        _validate_package_name(package)
        _validate_dependencies(package, dependencies)

    _validate_repository_references(repository)
    return repository

@dataclass
class GraphState:
    graph: dict
    visited: set
    active: set
    stack: list
    cycles: list
    get_dependencies: object

def _record_cycle(dependency, stack, cycles):
    current_path = [package for package, _ in stack]
    cycle_start = current_path.index(dependency)
    cycles.append(current_path[cycle_start:] + [dependency])


def _process_dependency(dependency, current_package, state):
    state.graph[current_package].append(dependency)

    if dependency in state.active:
        _record_cycle(dependency, state.stack, state.cycles)
        return

    if dependency in state.visited:
        return

    state.visited.add(dependency)
    state.active.add(dependency)
    state.graph[dependency] = []

    state.stack.append(
        (dependency, iter(state.get_dependencies(dependency)))
    )


def build_dependency_graph(root_package, get_dependencies):
    graph = {root_package: []}
    visited = {root_package}
    active = {root_package}
    cycles = []

    stack = [(root_package, iter(get_dependencies(root_package)))]
    state = GraphState(
        graph=graph,
        visited=visited,
        active=active,
        stack=stack,
        cycles=cycles,
        get_dependencies=get_dependencies
    )

    while stack:
        current_package, dependencies_iterator = stack[-1]

        try:
            dependency = next(dependencies_iterator)
        except StopIteration:
            active.remove(current_package)
            stack.pop()
            continue

        _process_dependency(
            dependency,
            current_package,
            state
        )

    return graph, cycles


def build_reverse_graph(repository):
    reverse_graph = {package: [] for package in repository}

    for package, dependencies in repository.items():
        for dependency in dependencies:
            reverse_graph[dependency].append(package)

    return reverse_graph


def find_reverse_dependencies(root_package, reverse_graph):
    graph, cycles = build_dependency_graph(
        root_package,
        lambda package: reverse_graph[package]
    )

    reverse_dependencies = [
        package for package in graph if package != root_package
    ]

    return reverse_dependencies, cycles
