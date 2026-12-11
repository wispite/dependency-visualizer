
from pathlib import Path
import shutil
import subprocess

from main import build_remote_graph


REPOSITORY_URL = "https://api.nuget.org/v3/index.json"

PACKAGES = [
    ("Newtonsoft.Json", "13.0.3"),
    ("Serilog", "4.2.0"),
    ("Microsoft.Extensions.Logging", "8.0.1"),
    ("Microsoft.EntityFrameworkCore", "8.0.11"),
    ("Swashbuckle.AspNetCore", "6.6.2"),
    ("AutoMapper", "13.0.1"),
    ("Polly", "8.5.0"),
    ("FluentValidation", "11.11.0"),
    ("Dapper", "2.1.35"),
    ("NLog", "5.3.4"),
]


def escape_label(value):
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _graph_header():
    return [
        "digraph AllPackageDependencies {",
        '    graph [rankdir="LR", compound=true, overlap=false, '
        'splines=true, nodesep=0.25, ranksep=0.7];',
        '    node [shape=box, style="rounded,filled", '
        'fillcolor=lightblue, fontname="Arial", fontsize=9];',
        '    edge [color=gray50, arrowsize=0.6];',
        "",
    ]


def _append_nodes(lines, graph, prefix, package):
    for node in graph:
        node_id = prefix + node.lower()
        label = escape_label(node)

        if node.lower() == package.lower():
            lines.append(
                f'        "{node_id}" [label="{label}", fillcolor=gold];'
            )
        else:
            lines.append(f'        "{node_id}" [label="{label}"];')


def _append_edges(lines, graph, prefix):
    for node, dependencies in graph.items():
        source = prefix + node.lower()

        for dependency in dependencies:
            target = prefix + dependency.lower()
            lines.append(f'        "{source}" -> "{target}";')


def _append_package_cluster(lines, index, package, version, graph):
    lines.extend([
        f"    subgraph cluster_{index} {{",
        '        style="rounded";',
        '        color=gray60;',
        f'        label="{escape_label(package)} {version}";',
    ])

    prefix = f"p{index}_"
    _append_nodes(lines, graph, prefix, package)
    _append_edges(lines, graph, prefix)
    lines.extend(["    }", ""])


def _process_package(lines, index, package, version):
    print(f"\n[{index + 1}/{len(PACKAGES)}] Loading {package} {version}...")

    try:
        graph, _cycles, _resolved = build_remote_graph(
            REPOSITORY_URL,
            package,
            version,
        )
        _append_package_cluster(lines, index, package, version, graph)

        edge_count = sum(len(deps) for deps in graph.values())
        print(f"Done: {len(graph)} nodes, {edge_count} edges")
        return True

    except Exception as error:
        print(f"Could not process {package}: {error}")
        return False


def _render_graph(lines, successful):
    if successful == 0:
        print("\nNo package graphs were generated.")
        return

    output_dir = Path("visualizations")
    output_dir.mkdir(exist_ok=True)

    dot_path = output_dir / "all-packages.dot"
    svg_path = output_dir / "all-packages.svg"
    dot_path.write_text("\n".join(lines), encoding="utf-8")

    dot_executable = shutil.which("dot")
    if dot_executable is None:
        print("Graphviz not found. DOT file saved:", dot_path)
        return

    subprocess.run(
        [dot_executable, "-Tsvg", str(dot_path), "-o", str(svg_path)],
        check=True,
    )

    print("\n===================================")
    print(f"Successfully processed packages: {successful}")
    print(f"DOT file: {dot_path}")
    print(f"Combined graph: {svg_path}")
    print("===================================")


def main():
    """Build and render dependency graphs for configured packages."""
    lines = _graph_header()
    successful = 0

    for index, (package, version) in enumerate(PACKAGES):
        if _process_package(lines, index, package, version):
            successful += 1

    lines.append("}")
    _render_graph(lines, successful)


if __name__ == "__main__":
    main()
