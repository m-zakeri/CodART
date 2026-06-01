import os
import pandas as pd
from collections import deque
from codart.cfg_generator.src.cfg_from_stdin import main as cfg_main


class TestabilityProcessor:

    class CFGAnalyzer:
        def __init__(self, output_list):
            self.output_list = output_list
            self.paths = self.find_paths_from_output()

        def find_paths_from_output(self):
            all_paths = []

            for nodes in self.output_list:
                node_dict = {
                    node['basic node id']: node
                    for node in sorted(nodes, key=lambda x: x.get('basic node id', 0))
                }

                start_nodes = sorted(
                    node['basic node id']
                    for node in nodes if not node['previous node']
                )

                method_paths = []

                def is_loop_node(node_id):
                    visited = set()
                    stack = [node_id]
                    while stack:
                        current = stack.pop()
                        if current in visited:
                            return True
                        visited.add(current)
                        stack.extend(sorted(node_dict[current]['next node']))
                    return False

                def get_full_loop(node_id):
                    loop_path = []
                    visited = set()
                    current = node_id
                    while current not in visited:
                        visited.add(current)
                        loop_path.append(current)
                        next_nodes = node_dict[current]['next node']
                        if not next_nodes:
                            break
                        current = sorted(next_nodes)[0]
                    return loop_path

                # BFS PATH ENUMERATION
                for start in start_nodes:
                    queue = deque()
                    queue.append(([], start, {}))  # (path, node, loop_count)

                    while queue:
                        path, current_node, loop_count = queue.popleft()
                        node = node_dict[current_node]
                        new_path = path + [current_node]

                        is_end_node = (node['end nodes'] == [None])

                        if is_end_node:
                            method_paths.append(new_path)

                            if is_loop_node(current_node):
                                full_loop = get_full_loop(current_node)
                                for repeat in range(1, 3):
                                    looped = new_path[:]
                                    for _ in range(repeat):
                                        for ln in full_loop:
                                            if looped[-1] != ln:
                                                looped.append(ln)
                                    if looped[-1] != current_node:
                                        looped.append(current_node)
                                    method_paths.append(looped)

                        for next_node in sorted(node['next node']):
                            new_loop_count = loop_count.copy()
                            if next_node in new_path:
                                new_loop_count[next_node] = new_loop_count.get(next_node, 0) + 1
                                if new_loop_count[next_node] > 2:
                                    continue
                            queue.append((new_path, next_node, new_loop_count))

                all_paths.append(sorted(method_paths, key=lambda x: tuple(x)))

            return all_paths

    # TESTABILITY CALCULATOR
    class TestabilityCalculator:
        def __init__(self, paths, output_list):
            self.paths = paths
            self.output_list = output_list
            self.method_testability = self.calculate_node_testability_by_method()

        def calculate_node_testability_by_method(self):
            method_testability = {}

            for idx, path_list in enumerate(self.paths):
                total_paths = len(path_list)
                node_count = {}
                all_nodes = set()

                for p in path_list:
                    unique_nodes = set(p)
                    all_nodes.update(unique_nodes)
                    for n in unique_nodes:
                        node_count[n] = node_count.get(n, 0) + 1

                method_name = self.output_list[idx][0]['function name']

                method_testability[method_name] = {}

                all_nodes_in_method = {
                    n['basic node id']
                    for n in self.output_list[idx]
                }

                for node in sorted(all_nodes_in_method):
                    value = node_count.get(node, 0) / total_paths if total_paths else 0.0
                    method_testability[method_name][node] = value

            return {
                m: dict(sorted(v.items()))
                for m, v in sorted(method_testability.items())
            }

        def calculate_weighted_average_testability(self):
            total_score = 0.0
            total_weight = 0.0

            for node_testability in self.method_testability.values():
                n = len(node_testability)
                if n == 0:
                    continue
                avg = sum(node_testability.values()) / n
                weight = 1.0 / n
                total_score += avg * weight
                total_weight += weight

            return total_score / total_weight if total_weight else 0.0

    def process_java_file(self, java_file):
        try:
            output_list = cfg_main(java_file)
            cfg_analyzer = self.CFGAnalyzer(output_list)
            calculator = self.TestabilityCalculator(cfg_analyzer.paths, output_list)
            return calculator.calculate_weighted_average_testability()

        except Exception as e:
            print(f" Error processing {java_file}: {e}")
            return None


def main(root_path):
    processor = TestabilityProcessor()
    file_testabilities = []

    print("\n Collecting Java files...")

    java_files = []
    if os.path.isfile(root_path) and root_path.endswith(".java"):
        java_files.append(root_path)
    else:
        for root, _, files in os.walk(root_path):
            for f in files:
                if f.endswith(".java"):
                    java_files.append(os.path.join(root, f))

    print(f" Total Java files: {len(java_files)}")

    for idx, java_file in enumerate(sorted(java_files), 1):
        safe = java_file.encode("utf-8", errors="replace").decode("utf-8")
        print(f"({idx}/{len(java_files)}) {safe}")
        value = processor.process_java_file(java_file)
        if value is not None:
            file_testabilities.append(value)

    # FINAL PROJECT TESTABILITY
    if file_testabilities:
        project_testability = sum(file_testabilities) / len(file_testabilities)
        print(f"\n PROJECT TESTABILITY: {project_testability:.4f}")

        df = pd.DataFrame([{
            "Project": root_path,
            "Testability": round(project_testability, 4)
        }])

        df.to_csv(
            "project_testability_summary.csv",
            index=False,
            encoding="utf-8-sig"
        )
    else:
        print("\n No valid testability values computed.")


if __name__ == "__main__":
    root = "C:/Users/98910/Desktop/rrrr/jdo"
    main(root)
