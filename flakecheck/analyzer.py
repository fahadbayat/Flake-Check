import ast
import os


def find_causes(function_node):
    causes = []
    for node in ast.walk(function_node):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "random":
                causes.append("uses random")
            if node.value.id == "time" and node.attr in ("sleep", "time"):
                causes.append("depends on time")
            if node.value.id in ("requests", "socket", "urllib"):
                causes.append("uses network")
        if isinstance(node, ast.Global):
            causes.append("uses global state")
    return causes


def find_global_names(tree):
    names = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
    return names


def uses_global_names(function_node, global_names):
    used = {node.id for node in ast.walk(function_node) if isinstance(node, ast.Name)}
    return used & global_names


def analyze_tree(tree):
    global_names = find_global_names(tree)
    analysis = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            causes = find_causes(node)
            if uses_global_names(node, global_names):
                causes.append("uses shared module-level state")
            analysis[node.name] = sorted(set(causes))
    return analysis


def analyze_file(test_file):
    with open(test_file, encoding="utf-8") as file:
        tree = ast.parse(file.read())
    return analyze_tree(tree)


def analyze_path(path):
    if os.path.isfile(path):
        return analyze_file(path)
    analysis = {}
    for folder, _, files in os.walk(path):
        for file_name in files:
            if file_name.startswith("test_") and file_name.endswith(".py"):
                try:
                    analysis.update(analyze_file(os.path.join(folder, file_name)))
                except (SyntaxError, UnicodeDecodeError):
                    pass
    return analysis