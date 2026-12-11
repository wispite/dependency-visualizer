
import shutil
import subprocess
import webbrowser
from pathlib import Path


def _escape_dot(value):
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _collect_cycle_nodes(cycles):
    return {package for cycle in cycles for package in cycle}


def _build_node_lines(graph, cycle_nodes):
    lines = []

    for package in graph:
        escaped = _escape_dot(package)

        if package in cycle_nodes:
            lines.append(f'    "{escaped}" [fillcolor=lightcoral];')
        else:
            lines.append(f'    "{escaped}";')

    return lines


def _build_edge_lines(graph):
    lines = []

    for package, dependencies in graph.items():
        source = _escape_dot(package)

        for dependency in dependencies:
            target = _escape_dot(dependency)
            lines.append(f'    "{source}" -> "{target}";')

    return lines


def _build_dot_description(graph, cycles):
    cycle_nodes = _collect_cycle_nodes(cycles)

    lines = [
        "digraph DependencyGraph {",
        '    graph [rankdir="LR", nodesep=0.35, ranksep=0.8];',
        '    node [shape=box, style="rounded,filled", '
        'fillcolor=lightblue, fontname="Arial", fontsize=10];',
        '    edge [color=gray50, arrowsize=0.7];',
        "",
    ]

    lines.extend(_build_node_lines(graph, cycle_nodes))
    lines.append("")
    lines.extend(_build_edge_lines(graph))
    lines.append("}")

    return "\n".join(lines)


def _get_output_paths(output_name):
    project_dir = Path(__file__).resolve().parent.parent
    output_dir = project_dir / "visualizations"
    output_dir.mkdir(exist_ok=True)

    return (
        output_dir / f"{output_name}.dot",
        output_dir / f"{output_name}.svg",
    )


def _render_svg(dot_path, svg_path):
    dot_executable = shutil.which("dot")

    if dot_executable is None:
        print("Graphviz is not installed or not found in PATH.")
        return False

    subprocess.run(
        [dot_executable, "-Tsvg", str(dot_path), "-o", str(svg_path)],
        check=True,
    )
    print(f"SVG visualization saved: {svg_path}")
    return True


def generate_graphviz(
    graph,
    cycles=None,
    output_name="dependency-graph",
    open_browser=False,
):
    """Create DOT and SVG dependency graph files."""
    if cycles is None:
        cycles = []

    dot_description = _build_dot_description(graph, cycles)
    dot_path, svg_path = _get_output_paths(output_name)
    dot_path.write_text(dot_description, encoding="utf-8")

    print(f"\nDOT file saved: {dot_path}")

    if _render_svg(dot_path, svg_path) and open_browser:
        webbrowser.open(svg_path.resolve().as_uri())
        print("Visualization opened in browser.")

    return dot_description
