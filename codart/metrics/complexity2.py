import time

import antlr4

from design_4_testability import config2
from design_4_testability.class_diagram_extraction.class_diagram2 import ClassDiagram
# from design_4_testability.config import test_class_diagram

import networkx as nx
import csv


class Complexity():
    def __init__(self, class_diagram):
        self.class_diagram = class_diagram.class_diagram_graph
        self.CDG = class_diagram.get_CDG()

        # calculate hierarchical inheritance complexity
        self.inheritance_complexity_dic = {}
        candidate_nodes = self.__find_inheritance_candidates()
        for node in candidate_nodes:
            self.inheritance_complexity_dic[node] = self.__calculate_inheritance_complexity(node)

    def calculate_interaction_complexity(self, source, target):
        complexity = 1
        has_path = False
        for path in nx.all_simple_paths(self.class_diagram, source=source, target=target):
            has_path = True
            complexity *= self.__calculate_path_complexity(path)
        if not has_path:
            complexity = None
        return complexity

    def __calculate_path_complexity(self, path):
        complexity = 1
        for i in range(len(path) - 1):
            u, v = path[i], path[i + 1]
            if self.CDG.has_edge(u, v) and self.CDG[u][v].get('relation_type') == 'use_def':
                if u in self.inheritance_complexity_dic:
                    complexity *= self.inheritance_complexity_dic[u]
        return complexity

    def __calculate_inheritance_complexity(self, node):
        complexity = 0
        stack = []
        stack.append(node)

        depth_dic = {node:1}
        while stack != []:
            current_node = stack.pop()
            is_leave = True
            for neighbor in self.CDG[current_node]:
                if (current_node in self.CDG[neighbor]):
                    if self.CDG[current_node][neighbor]['relation_type'] == 'child' and self.CDG[neighbor][current_node]['relation_type'] == 'parent':
                        is_leave = False
                        stack.append(neighbor)
                        depth_dic[neighbor] = depth_dic[current_node] + 1

            if is_leave:
                complexity += depth_dic[current_node] * (depth_dic[current_node] - 1)
        return complexity

    def __find_inheritance_candidates(self):
        candidates = set()
        for edge in self.CDG.edges:
            if self.CDG.edges[edge]['relation_type'] == 'parent':
                candidates.add(edge[1])
        return candidates

    def get_matrix(self):
        start_time = time.time()
        node_list = list(self.CDG.nodes)
        no_nodes = len(node_list)
        node_list.sort()

        matrix = []
        for s in range(no_nodes):
            matrix.append([])
            for d in range(no_nodes):
                if self.CDG.nodes[node_list[s]]['type'] == "class" and self.CDG.nodes[node_list[d]]['type'] == "class":
                    complexity = self.calculate_interaction_complexity(node_list[s], node_list[d])
                    matrix[s].append(complexity)
                else:
                    matrix[s].append(None)
        execution_time = time.time() - start_time
        return matrix, execution_time

    @staticmethod
    def get_avg_of_matrix(matrix):
        n = 0
        s = 0
        for i in matrix:
            for j in i:
                if j is not None:
                    n += 1
                    s += j
        return s / n

    @staticmethod
    def get_sum_of_matrix(matrix):
        s = 0
        for i in matrix:
            for j in i:
                if j is not None:
                    s += j
        return s

    def save_csv(self, path):
        node_list = list(self.CDG.nodes)
        no_nodes = len(node_list)
        node_list.sort()
        header = ['src', 'dest', 'complexity']

        with open(path, 'w', encoding='UTF8') as f:
            writer = csv.writer(f)

            # write the header
            no_row = 0
            writer.writerow(header)
            for s in range(no_nodes):
                for d in range(no_nodes):
                    print(s, d)
                    if self.CDG.nodes[node_list[s]]['type'] == "class" and self.CDG.nodes[node_list[d]][
                        'type'] == "class":
                        complexity = self.calculate_interaction_complexity(str(node_list[s]), str(node_list[d]))
                        no_row += 1


if __name__ == "__main__":
    import os
    import pandas as pd
    import csv
    from design_4_testability.config2 import projects_info
    from design_4_testability.class_diagram_extraction.class_diagram import ClassDiagram


    output_csv = "results_complexity.csv"

    # اگه فایل وجود نداره، هدرشو بنویس
    if not os.path.exists(output_csv):
        with open(output_csv, mode='w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(["Project Name", "Address", "Number of Nodes", "Sum of Complexities", "Average Complexity"])

    for java_project in projects_info:
        java_project_address = projects_info[java_project]['path']
        print(f'\n=== Running project: {java_project} ===')
        print('java_project_address:', java_project_address)

        base_dirs = projects_info[java_project]['base_dirs']
        print('base_dirs:', base_dirs)

        try:
            cd = ClassDiagram(java_project_address=java_project_address, base_dirs=base_dirs, files=[], index_dic={})
            cd.make_class_diagram()

            c = Complexity(cd)
            node_list = list(cd.class_diagram_graph.nodes)
            node_count = len(node_list)

            total_complexity = 0

            for source in node_list:
                for target in node_list:
                    if source != target:
                        complexity = c.calculate_interaction_complexity(source, target)
                        if complexity is not None:
                            total_complexity += complexity
                            print(f"Interaction Complexity between {source} and {target}: {complexity}")
                        else:
                            print(f"Warning: None value between {source} and {target}")

            if node_count > 0:
                average_complexity = total_complexity / node_count
            else:
                average_complexity = 0

            print(f"\n✅ Project: {java_project}")
            print(f"📊 Nodes: {node_count}")
            print(f"📊 Total Complexity: {total_complexity}")
            print(f"📊 Average Complexity: {average_complexity:.2f}")

            # ذخیره نتیجه در CSV
            with open(output_csv, mode='a', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    java_project,
                    java_project_address,
                    node_count,
                    total_complexity,
                    round(average_complexity, 2)
                ])

        except Exception as e:
            print(f"❌ Error processing project {java_project}: {e}")