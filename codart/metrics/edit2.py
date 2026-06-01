import math
import os
import sys

import numpy as np
from graphviz import Digraph
from codart.utility.directory_utils import create_understand_database
from collections import defaultdict, deque
import understand as und
import copy
import json
import copy
import pandas as pd
from collections import defaultdict


os.add_dll_directory("C:\\Program Files\\SciTools\\bin\\pc-win64\\")
sys.path.append("C:\\Program Files\\SciTools\\bin\\pc-win64\\python")


class ECGExtractor:
    def __init__(self, udb_path):
        self.udb_path = udb_path
        self.db = self.open_udb()

    def open_udb(self):
        try:
            db = und.open(self.udb_path)
            return db
        except und.UnderstandError as e:
            print(f"Error opening Understand database: {e}")
            return None

    def extract_class_members(self, class_entity):
        methods = []
        fields = []

        for member in class_entity.ents("Define", "Java Variable"):
            fields.append(member)
        for member in class_entity.ents("Define", "Java Method"):
            method_identifier = f"{member.longname()}({member.parameters()})"
            methods.append((member, method_identifier))  # Include parameter details
            for mem in member.ents("Override", "Java Method"):
                method_identifier = f"{mem.longname()}({mem.parameters()})'"
                methods.append((mem, method_identifier))
                for mem2 in mem.ents("Set, Modify", "Java Variable"):
                    fields.append(mem2)
            for mem in member.ents("Set, Modify", "Protected Java Variable"):
                fields.append(mem)
        return methods, list(set(fields))

    def extract_ecg_with_categories(self):
        ecg = {}

        for class_entity in self.db.ents("Class"):
            if class_entity.library():
                continue  # Skip classes like java.lang.RuntimeException

            file_ref = class_entity.ref("Definein")
            if not file_ref or not file_ref.file():
                continue  # Skip if there's no valid file reference

            file_path = file_ref.file().longname()
            print(f"Processing class: {class_entity.longname()} in {file_path}")
            methods_with_identifiers, fields = self.extract_class_members(class_entity)

            M_C = [method_id for _, method_id in methods_with_identifiers]
            F_C = [field.longname() for field in fields]
            Emf = set()
            Emm = set()

            for method, method_id in methods_with_identifiers:
                method_refs = method.refs()
                return_refs = method.refs("Return")
                for field in fields:
                    for ref in method_refs:
                        if ref.ent().longname() == field.longname():
                            ref_kind = ref.kind().name()
                            if method.kind().check("Constructor"):
                                relation = "c"
                            elif ref_kind in ["Set", "Modify", "Write"]:
                                relation = "t"
                            elif any(ref.ent().longname() == field.longname() for ref in return_refs):
                                relation = "r"
                            else:
                                relation = "o"
                            Emf.add((method_id, field.longname(), relation))

                for ref in method.refs("Call, Extend, Define", "Method"):
                    callee = ref.ent()
                    callee_identifier = f"{callee.longname()}({callee.parameters()})"
                    if callee in [m for m, _ in methods_with_identifiers]:
                        Emm.add((method_id, callee_identifier))

            ecg[class_entity.longname()] = {
                "M(C)": M_C,
                "F(C)": F_C,
                "Emf": list(Emf),
                "Emm": list(Emm)
            }

        return ecg

    def save_ecg_to_file(self, ecg, output_file):
        with open(output_file, "w") as f:
            json.dump(ecg, f, indent=4)
        print(f"ECG saved to {output_file}")

    def visualize_ecg(self, ecg, output_folder):
        if not os.path.exists(output_folder):
            os.makedirs(output_folder)

        for class_name, data in ecg.items():
            graph = Digraph(format="png", engine="dot")

            for method in data["M(C)"]:
                subgraph = Digraph(name=f"cluster_{method}")
                subgraph.attr(style="dashed", label=method.split(".")[-1])

                subgraph.node(
                    method,
                    shape="circle",
                    style="filled",
                    fillcolor="lightblue",
                    label="",
                    fixedsize="true",
                    width="1",
                    height="1",
                )

                for ref_method, field, label in data["Emf"]:
                    if ref_method == method:
                        field_label = field.split(".")[-1]
                        field_node_id = f"{method}_{field}"
                        subgraph.node(
                            field_node_id,
                            shape="box",
                            style="filled",
                            fillcolor="lightgreen",
                            label=field_label,
                            fixedsize="true",
                            width="1.2",
                            height="1.2",
                            fontsize="10"
                        )
                        subgraph.edge(method, field_node_id, color="orange", style="solid")

                for caller, callee in data["Emm"]:
                    if caller == method:
                        callee_label = callee.split(".")[-1]
                        subgraph.node(
                            callee,
                            shape="circle",
                            style="filled",
                            fillcolor="lightblue",
                            label=callee_label,
                            fixedsize="true",
                            width="2",
                            height="2",
                            fontsize="10"
                        )
                        subgraph.edge(method, callee, color="blue", style="solid")

                graph.subgraph(subgraph)

            output_file = os.path.join(output_folder, f"{class_name}_ecg")
            graph.render(output_file)
            print(f"Graph for class {class_name} saved to {output_file}.png")


class MatrixProcessor:
    def process_json_and_create_matrices(self, json_data):
        data = json.loads(json_data)
        base_class_matrix = {}
        derived_class_matrix = {}
        class_matrices = {}
        inheritance_map = defaultdict(list)
        for class_name, class_data in data.items():
            if "M(C)" in class_data:
                columns = []
                for method in class_data["M(C)"]:
                    method_parts = method.split(".")
                    method_class = method_parts[0]
                    method_name = method_parts[1]
                    columns.append(method_name)
                    if method_class != class_name:
                        inheritance_map[class_name].append(method_class)

                rows = [entry.split(".", 1)[1].split(".")[-1] for entry in class_data.get("F(C)", []) if
                        class_name + "." in entry]
                matrix = {"columns": columns, "rows": sorted(set(rows))}
                class_matrices[class_name] = matrix

        for class_name in class_matrices:
            if class_name in inheritance_map:
                for parent_class, parents in inheritance_map.items():  # Fixed loop variable
                    parent_columns = []
                    parent_rows = []
                    derived_matrix = class_matrices[class_name]  # Create a proper reference

                    for parent in parents:
                        if parent in class_matrices:
                            parent_columns.extend(class_matrices[parent]["columns"])
                            parent_rows.extend(class_matrices[parent]["rows"])

                    parent_columns = list(dict.fromkeys(parent_columns))
                    parent_rows = list(dict.fromkeys(parent_rows))
                    derived_matrix["columns"] = parent_columns + [col for col in derived_matrix["columns"] if
                                                                  col not in parent_columns]
                    derived_matrix["rows"] = parent_rows + [row for row in derived_matrix["rows"] if
                                                            row not in parent_rows]

                    derived_class_matrix[class_name] = derived_matrix  # Correct assignment
            else:
                base_class_matrix[class_name] = class_matrices[class_name]

        return base_class_matrix, derived_class_matrix, inheritance_map

    def extract_emf_data(self, json_data):
        data = json.loads(json_data)
        emf_data = [emf for class_data in data.values() for emf in class_data.get("Emf", [])]
        return emf_data

    def create_empty_matrix_for_all_classes(self, base_class_matrix, derived_class_matrix):
        empty_matrices = {}
        for class_name, matrix in {**base_class_matrix, **derived_class_matrix}.items():
            rows, columns = matrix["rows"], matrix["columns"]
            empty_matrices[class_name] = {
                "rows": rows,
                "columns": columns,
                "matrix": [[0] * len(columns) for _ in range(len(rows))],
            }
        return empty_matrices

    def match_emf_data_for_base_classes(self, base_classes, emf_data, empty_matrices):
        emf_matches = []
        seen_matches = set()

        for class_name, matrix in base_classes.items():
            for row in matrix["rows"]:
                for column in matrix["columns"]:
                    for emf_entry in emf_data:
                        row_match = row == emf_entry[1].split(".")[-1]
                        column_name = column.split("(")[0]
                        column_params = column.split("(")[1].split(")")[0] if "(" in column else ""
                        emf_method_full = emf_entry[0]
                        emf_method_name = emf_method_full.split("(")[0].split(".")[-1]
                        emf_params = emf_method_full.split("(")[1].split(")")[0] if "(" in emf_method_full else ""
                        method_match = column_name == emf_method_name
                        params_match = column_params == emf_params
                        class_match = emf_method_full.split(".")[0] == class_name

                        if row_match and method_match and params_match and class_match:
                            match_key = (class_name, row, column, tuple(emf_entry))
                            if match_key not in seen_matches:
                                seen_matches.add(match_key)
                                emf_matches.append({
                                    "class": class_name,
                                    "row": row,
                                    "column": column,
                                    "emf_entry": emf_entry
                                })
                                row_idx = matrix["rows"].index(row)
                                col_idx = matrix["columns"].index(column)
                                type_value = emf_entry[2] if len(emf_entry) > 2 else "Unknown"
                                # empty_matrices[class_name]["matrix"][row_idx][col_idx] = type_value
                                # scenario-I Append the new value to existing values, separated by a comma
                                current_value = empty_matrices[class_name]["matrix"][row_idx][col_idx]
                                if current_value:
                                    existing_values = current_value.split(", ")
                                    if type_value not in existing_values:  # Only add if it's unique
                                        existing_values.append(type_value)
                                    empty_matrices[class_name]["matrix"][row_idx][col_idx] = ", ".join(existing_values)
                                else:
                                    empty_matrices[class_name]["matrix"][row_idx][col_idx] = type_value

        return emf_matches

    def match_emf_data(self, derived_class_matrix, emf_data, empty_matrices):
        emf_matches = []
        seen_matches = set()

        for class_name, matrix in derived_class_matrix.items():
            for row in matrix["rows"]:
                # Find matching emf entries for this row
                matching_emf_entries = [
                    emf_entry for emf_entry in emf_data
                    if row == emf_entry[1].split(".")[-1] and emf_entry[1].split(".")[0] == class_name
                ]

                if not matching_emf_entries:
                    continue  # Skip this row if no matching class found in emf_data
                seen_with_apostrophe = set()

                for column in matrix["columns"]:
                    clean_column = column.strip()
                    if clean_column.endswith("'"):
                        seen_with_apostrophe.add(clean_column[:-1])

                for column in matrix["columns"]:
                    clean_column = column.strip()
                    # If the clean version (without apostrophe) is in seen_with_apostrophe, skip it
                    if not clean_column.endswith("'") and clean_column in seen_with_apostrophe:
                        continue  # Skip this column
                    for emf_entry in matching_emf_entries:
                        row_match = row == emf_entry[1].split(".")[-1]
                        column_name = column.split("(")[0]
                        column_params = column.split("(")[1].split(")")[0] if "(" in column else ""
                        emf_method_full = emf_entry[0]
                        emf_method_name = emf_method_full.split("(")[0].split(".")[-1]
                        emf_params = emf_method_full.split("(")[1].split(")")[0] if "(" in emf_method_full else ""
                        method_match = column_name == emf_method_name
                        params_match = column_params == emf_params
                        class_match = emf_method_full.split(".")[0] == class_name

                        if row_match and method_match and params_match and class_match:
                            match_key = (class_name, row, column, tuple(emf_entry))
                            if match_key not in seen_matches:
                                seen_matches.add(match_key)
                                emf_matches.append({
                                    "class": class_name,
                                    "row": row,
                                    "column": column,
                                    "emf_entry": emf_entry
                                })
                                row_idx = matrix["rows"].index(row)
                                col_idx = matrix["columns"].index(column)
                                type_value = emf_entry[2] if len(emf_entry) > 2 else "Unknown"
                                current_value = empty_matrices[class_name]["matrix"][row_idx][col_idx]
                                if current_value:
                                    existing_values = current_value.split(", ")
                                    if type_value not in existing_values:
                                        existing_values.append(type_value)
                                    empty_matrices[class_name]["matrix"][row_idx][col_idx] = ", ".join(existing_values)
                                else:
                                    empty_matrices[class_name]["matrix"][row_idx][col_idx] = type_value

        # 🔥 Now, keep only matches where method's class matches class_name
        emf_matches = [
            match for match in emf_matches
            if match["emf_entry"][0].split(".")[0] == match["class"]
        ]

        return emf_matches

    def update_matrix(self, empty_matrices):
        for class_name, matrix_data in empty_matrices.items():
            for i, row in enumerate(matrix_data["rows"]):
                for j, column in enumerate(matrix_data["columns"]):
                    if isinstance(matrix_data["matrix"][i][j], str):
                        matrix_data["matrix"][i][j] = f"{matrix_data['matrix'][i][j]}"  # No subscript added here
        return empty_matrices

    def draw_matrices_with_pandas(self, matrices, title):
        print(f"\n{title}:\n" + "=" * 50)
        for class_name, matrix_data in matrices.items():
            columns_with_params = matrix_data["columns"]  # Simplified redundant loop

            df = pd.DataFrame(matrix_data["matrix"], index=matrix_data["rows"], columns=columns_with_params)  # Fixed missing matrix structure
            # Replace 0 values with NaN
            df.replace(0, np.nan, inplace=True)
            print(f"\nMatrix for class: {class_name}")
            print(df)
            print("-" * 50)

    def extract_emm_data_for_base_classes(self, json_file_path, base_classes):
        with open(json_file_path, 'r', encoding='utf-8') as file:
            json_data = file.read()

        if not json_data.strip():
            raise ValueError("JSON file is empty or contains only whitespace.")

        try:
            data = json.loads(json_data)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON format: {e}")

        emm_data = []

        for class_name, class_data in data.items():
            if class_name in base_classes:
                emm_data.extend(class_data.get("Emm", []))  # Add Emm data to the list

        return emm_data

    def propagate_values_based_on_emm(self, first_level_dum_for_base_classes, empty_matrices, emm_data):
        call_graph = {}
        for caller, callee in emm_data:
            call_graph.setdefault(caller, []).append(callee)

        def get_final_methods(method, visited):
            if method not in call_graph or method in visited:
                return {method}  # Return the method itself if no further calls

            visited.add(method)
            final_methods = set()
            for next_method in call_graph[method]:
                print("***", next_method)
                final_methods.update(get_final_methods(next_method, visited))
                print("--", final_methods)

            return final_methods if final_methods else {method}  # Return method itself if no further calls

        for class_name, matrix_data in empty_matrices.items():
            if class_name not in first_level_dum_for_base_classes:
                continue

            source_matrix = first_level_dum_for_base_classes[class_name]  # Source matrix for propagation

            for row in matrix_data["rows"]:
                for col in matrix_data["columns"]:
                    method_key = f"{class_name}.{col}"  # Method key for call graph

                    if method_key in call_graph:
                        final_methods = get_final_methods(method_key, set())  # Get final methods
                        print("....", final_methods)

                        for final_method in final_methods:
                            final_method_name = final_method.split("(")[0].split(".")[-1]  # Extract method name
                            final_method_params = final_method.split("(")[1].split(")")[
                                0] if "(" in final_method else ""  # Extract method parameters

                            for existing_col in source_matrix["columns"]:
                                existing_col_name = existing_col.split("(")[0]  # Extract column name
                                existing_col_params = existing_col.split("(")[1].split(")")[
                                    0] if "(" in existing_col else ""  # Extract column parameters

                                if final_method_name == existing_col_name and final_method_params == existing_col_params:
                                    row_idx, col_idx = matrix_data["rows"].index(row), matrix_data["columns"].index(col)
                                    final_col_idx = source_matrix["columns"].index(existing_col)
                                    final_value = source_matrix["matrix"][row_idx][final_col_idx]

                                    if final_value != 0:
                                        matrix_data["matrix"][row_idx][col_idx] = final_value


        return first_level_dum_for_base_classes

    def propagate_through_call_graph(self,
                                     matrix_data_dict,
                                     emm_data,
                                     source_matrix_dict=None,
                                     is_derived=False,
                                     emf_data=None):
        """
        General method to propagate values through method call graph.

        Parameters:
        - matrix_data_dict: The matrices to update (empty_matrices or derived_class_matrix).
        - emm_data: EMM data as list of (caller, callee) tuples.
        - source_matrix_dict: Optional. Needed if propagating from first_level_dum_for_base_classes.
        - is_derived: If True, special logic for derived classes.
        - emf_data: Optional. Needed for derived class to pre-fill matrices.
        """
        from collections import defaultdict, deque

        call_graph = defaultdict(list)
        for caller, callee in emm_data:
            call_graph[caller].append(callee)

        def get_final_methods(method, visited):
            if method not in call_graph or method in visited:
                return {method}
            visited.add(method)
            final_methods = set()
            for next_method in call_graph[method]:
                final_methods.update(get_final_methods(next_method, visited))
            return final_methods if final_methods else {method}

        def bfs(start_method):
            queue = deque([start_method])
            visited = set()
            while queue:
                method = queue.popleft()
                for callee in call_graph.get(method, []):
                    if callee not in visited:
                        visited.add(callee)
                        queue.append(callee)
            return visited

        # === Step 1: For derived classes, prefill direct accesses (using emf_data) ===
        if is_derived and emf_data:
            for class_name, matrix_data in matrix_data_dict.items():
                rows, columns = matrix_data["rows"], matrix_data["columns"]

                if "matrix" not in matrix_data or not matrix_data["matrix"]:
                    matrix_data["matrix"] = [[0 for _ in range(len(columns))] for _ in range(len(rows))]
                matrix = matrix_data["matrix"]

                for emf_entry in emf_data:
                    method_full, attribute_full, value_type = emf_entry
                    method_class, method_name = method_full.split(".", 1)
                    attribute_class, attribute_name = attribute_full.split(".", 1)

                    if class_name == method_class == attribute_class:
                        possible_methods = [col for col in columns if col.startswith(method_name)]
                        if len(possible_methods) > 1:
                            overridden_method_name = next((col for col in possible_methods if col.endswith("'")),
                                                          method_name)
                        else:
                            overridden_method_name = method_name

                        if overridden_method_name in columns and attribute_name in rows:
                            row_idx = rows.index(attribute_name)
                            col_idx = columns.index(overridden_method_name)
                            matrix[row_idx][col_idx] = value_type

        # === Step 2: Build reachable methods ===
        reachable = defaultdict(set)
        if is_derived:
            for method in call_graph:
                reachable[method] = bfs(method)

        # === Step 3: Propagate ===
        for class_name, matrix_data in matrix_data_dict.items():
            rows = matrix_data["rows"]
            columns = matrix_data["columns"]
            matrix = matrix_data["matrix"]

            derived_fields = set(rows) if is_derived else None  # Only fields in derived class

            if not is_derived:
                # Base class logic: propagate from source_matrix
                if class_name not in source_matrix_dict:
                    continue

                source_matrix = source_matrix_dict[class_name]

                for row in rows:
                    for col in columns:
                        method_key = f"{class_name}.{col}"

                        if method_key in call_graph:
                            final_methods = get_final_methods(method_key, set())
                            for final_method in final_methods:
                                final_method_name = final_method.split("(")[0].split(".")[-1]
                                final_method_params = final_method.split("(")[1].split(")")[
                                    0] if "(" in final_method else ""

                                for existing_col in source_matrix["columns"]:
                                    existing_col_name = existing_col.split("(")[0]
                                    existing_col_params = existing_col.split("(")[1].split(")")[
                                        0] if "(" in existing_col else ""

                                    if final_method_name == existing_col_name and final_method_params == existing_col_params:
                                        row_idx = rows.index(row)
                                        col_idx = columns.index(col)
                                        final_col_idx = source_matrix["columns"].index(existing_col)
                                        final_value = source_matrix["matrix"][row_idx][final_col_idx]

                                        if final_value != 0:
                                            matrix[row_idx][col_idx] = final_value
            else:
                # Derived class logic: propagate field accesses through reachable methods
                for caller_full in reachable:
                    caller_class, caller_method = caller_full.split(".", 1)
                    if caller_class != class_name:
                        continue

                    possible_caller_methods = [col for col in columns if col.startswith(caller_method)]
                    if len(possible_caller_methods) > 1:
                        caller_method_in_matrix = next((col for col in possible_caller_methods if col.endswith("'")),
                                                       caller_method)
                    else:
                        caller_method_in_matrix = caller_method

                    if caller_method_in_matrix not in columns:
                        continue

                    caller_idx = columns.index(caller_method_in_matrix)

                    for callee_full in reachable[caller_full]:
                        callee_class, callee_method = callee_full.split(".", 1)
                        if callee_class != caller_class:
                            continue

                        possible_callee_methods = [col for col in columns if col.startswith(callee_method)]
                        if len(possible_callee_methods) > 1:
                            callee_method_in_matrix = next(
                                (col for col in possible_callee_methods if not col.endswith("'")), callee_method)
                        else:
                            callee_method_in_matrix = callee_method

                        if callee_method_in_matrix not in columns:
                            continue

                        callee_idx = columns.index(callee_method_in_matrix)

                        for row_idx, field_name in enumerate(rows):
                            if field_name not in derived_fields:
                                continue

                            callee_value = matrix[row_idx][callee_idx]
                            caller_value = matrix[row_idx][caller_idx]

                            if callee_value and callee_value != 'NaN':
                                if caller_value and caller_value != 'NaN':
                                    merged = ''
                                    for char in str(caller_value) + str(callee_value):
                                        if char not in merged:
                                            merged += char
                                    matrix[row_idx][caller_idx] = merged
                                else:
                                    matrix[row_idx][caller_idx] = callee_value
        return matrix_data_dict

    def extract_nonzero_columns(self, matrices):
        u_1 = []
        for class_name, matrix_data in matrices.items():
            for j, column in enumerate(matrix_data["columns"]):
                has_nonzero = any(matrix_data["matrix"][i][j] != "NaN" for i in range(len(matrix_data["rows"])))
                if has_nonzero:
                    u_1.append(column)
        return u_1

    def find_related_columns_for_base_classes(self, u_1, emm_data):
        related_pairs = []
        for pair in emm_data:
            method1 = pair[0].split(".")[1]
            method2 = pair[1].split(".")[1]
            if method1 in u_1 or method2 in u_1:
                related_pairs.append([method1, method2])
        return related_pairs

    def filter_related_pairs(self, matrices, related_pairs):
        filtered_pairs = []
        for pair in related_pairs:
            element1, element2 = pair
            for class_name, matrix_data in matrices.items():
                if element2 in matrix_data["columns"]:
                    col_idx = matrix_data["columns"].index(element2)
                    has_nonzero = any(matrix_data["matrix"][i][col_idx] != 0 for i in range(len(matrix_data["rows"])))
                    if has_nonzero:
                        filtered_pairs.append(pair)
                    break
        return filtered_pairs

    def update_final_list_based_on_filtered_pairs(self, emf_matches, filtered_pairs):
        result = [[entry['row'], entry['column']] for entry in emf_matches]
        list2_dict = defaultdict(list)
        for item in filtered_pairs:
            list2_dict[item[1]].append(item[0])

        final_list = []
        for item in result:
            if item[1] in list2_dict:
                for value in list2_dict[item[1]]:
                    final_list.append(item + [value])
            else:
                final_list.append(item)

        updated_final_list = []
        processed_indices = set()
        for item in final_list:
            if item[-1] in [pair[1] for pair in filtered_pairs]:
                matching_pairs = [pair[0] for pair in filtered_pairs if pair[1] == item[-1]]
                for pair_value in matching_pairs:
                    updated_item = item + [pair_value]
                    updated_final_list.append(updated_item)
                processed_indices.add(tuple(item))
            elif tuple(item) not in processed_indices:
                updated_final_list.append(item)

        return updated_final_list

    def create_union_of_dums(self, matrices, fourth_matrix, updated_final_list):
        union_of_dums = {}
        for class_name, matrix_data in matrices.items():
            rows = matrix_data["rows"]
            columns = matrix_data["columns"]
            fourth_matrix_data = fourth_matrix[class_name]["matrix"]
            fifth_matrix = copy.deepcopy(fourth_matrix_data)

            for item in updated_final_list:
                if len(item) >= 4:
                    row_name, col1, col2, col3 = item
                    if row_name in rows and col1 in columns and col2 in columns and col3 in columns:
                        row_idx = rows.index(row_name)
                        col1_idx = columns.index(col1)
                        col2_idx = columns.index(col2)
                        col3_idx = columns.index(col3)
                        value1 = fourth_matrix_data[row_idx][col1_idx]
                        value2 = fourth_matrix_data[row_idx][col2_idx]
                        value3 = fourth_matrix_data[row_idx][col3_idx]
                        if value1 == value2:
                            fifth_matrix[row_idx][col2_idx] = [value2, "R"]
                        if value2 == value3:
                            fifth_matrix[row_idx][col3_idx] = [value3, "R"]

                elif len(item) == 3:
                    row_name, col1, col2 = item
                    if row_name in rows and col1 in columns and col2 in columns:
                        row_idx = rows.index(row_name)
                        col1_idx = columns.index(col1)
                        col2_idx = columns.index(col2)
                        value1 = fourth_matrix_data[row_idx][col1_idx]
                        value2 = fourth_matrix_data[row_idx][col2_idx]
                        if value1 == value2:
                            fifth_matrix[row_idx][col2_idx] = [value2, "R"]

                elif len(item) == 2:
                    row_name, col_name = item
                    if row_name in rows and col_name in columns:
                        row_idx = rows.index(row_name)
                        col_idx = columns.index(col_name)
                        value = fourth_matrix_data[row_idx][col_idx]
                        fifth_matrix[row_idx][col_idx] = value

            union_of_dums[class_name] = {"rows": rows, "columns": columns, "matrix": fifth_matrix}

        return union_of_dums

    def compute_summary_row(self, matrix):
        """
        Compute the final summary row by collecting all unique values in each column.
        """
        summary_row = []
        num_rows = len(matrix)

        for col_idx in range(len(matrix[0])):  # Iterate over columns
            column_values = set()  # Using a set here directly to ensure uniqueness

            for row_idx in range(num_rows):
                cell = matrix[row_idx][col_idx]

                if isinstance(cell, str) and ', ' in cell:
                    values = cell.split(', ')  # Split by comma and space
                    for value in values:
                        column_values.add(value.upper())

                # Flatten lists (if a cell contains a list, extract its elements)
                elif isinstance(cell, list):
                    flat_values = map(str.upper, cell)  # Convert list items to uppercase
                else:
                    flat_values = [str(cell).upper()]  # Convert single value to uppercase

                # Add non-zero, non-NaN values to the set
                    for value in flat_values:
                        if value != "0" and value != "NAN":
                            column_values.add(value)  # Add directly to the set (ensures uniqueness)

            # Convert set to sorted list and join into a string
            unique_values = sorted(column_values)
            # Convert to final cell value
            summary_row.append(", ".join(unique_values) if unique_values else "NaN")  # Replace empty cells with NaN

        return summary_row

    def create_madum(self, union_of_dums):
        madum = {}
        for class_name, matrix_data in union_of_dums.items():
            rows = matrix_data["rows"]
            columns = matrix_data["columns"]
            fifth_matrix_data = matrix_data["matrix"]

            madum_matrix = []
            for row in fifth_matrix_data:
                new_row = []
                for col_idx, cell in enumerate(row):
                    # If column name matches the class name, set 'C'
                    if columns[col_idx].rstrip("()") == class_name:
                        new_row.append("c")
                    elif isinstance(cell, list) and "R" in cell:
                        new_row.append(['NaN'])
                    elif isinstance(cell, list) and isinstance(cell[0], str):
                        new_row.append(cell[0][0])
                    else:
                        new_row.append(cell)
                madum_matrix.append(new_row)

            # Compute the summary row dynamically
            summary_row = self.compute_summary_row(madum_matrix)
            madum_matrix.append(summary_row)

            madum[class_name] = {"rows": rows + ["Total"], "columns": columns, "matrix": madum_matrix}

        return madum

    def fill_quadrant_II_of_derived_classes(self, madum, derived_class_matrix, inheritance_map):
        """
        Fills Quadrant II of the derived class matrix by incorporating the DUM of the base class.
        This ensures that derived class methods that override base class methods inherit their field accesses.
        """

        for child_class, parent_classes in inheritance_map.items():
            for parent_class in parent_classes:
                if parent_class in madum and child_class in derived_class_matrix:
                    parent_matrix = madum[parent_class]
                    child_matrix = derived_class_matrix[child_class]

                    parent_rows, parent_columns, parent_values = (
                        parent_matrix["rows"],
                        parent_matrix["columns"],
                        parent_matrix["matrix"],
                    )
                    child_rows, child_columns = (
                        child_matrix["rows"],
                        child_matrix["columns"],
                    )
                    # Ensure child_matrix["matrix"] is initialized
                    if "matrix" not in child_matrix or not child_matrix["matrix"]:
                        child_matrix["matrix"] = [[0 for _ in range(len(child_columns))]
                                                  for _ in range(len(child_rows))]

                    # Copy values from parent_matrix to child_matrix
                    for i, row in enumerate(child_rows):
                        if row in parent_rows:
                            parent_row_idx = parent_rows.index(row)  # Find corresponding row in parent
                            for j, col in enumerate(child_columns):
                                if col in parent_columns:
                                    parent_col_idx = parent_columns.index(col)  # Find corresponding col in parent
                                    child_matrix["matrix"][i][j] = parent_values[parent_row_idx][parent_col_idx]

        return derived_class_matrix

    def get_local_methods_and_fields(self, inheritance_map, madum, derived_class_matrix):
        """
        Extracts local methods and fields for each derived class by subtracting inherited ones.
        """

        local_elements = {}  # Stores local methods and fields for each derived class

        for child_class, parent_classes in inheritance_map.items():
            if child_class not in derived_class_matrix:
                continue  # Skip if child class is not in the derived matrix

            child_matrix = derived_class_matrix[child_class]
            child_rows, child_columns = child_matrix["rows"], child_matrix["columns"]

            inherited_methods = set()
            inherited_fields = set()

            # Collect inherited methods and fields
            for parent_class in parent_classes:
                if parent_class in madum:
                    parent_matrix = madum[parent_class]
                    inherited_methods.update(parent_matrix["columns"])  # Methods are in rows
                    inherited_fields.update(parent_matrix["rows"])  # Fields are in columns

            # Identify local methods and fields
            local_fields = [row for row in child_rows if row not in inherited_fields]
            local_methods = [col for col in child_columns if col not in inherited_methods]

            local_elements[child_class] = {
                "methods": local_methods,
                "fields": local_fields
            }

        return local_elements

    import copy
    import math

    import math

    def is_nan_cell(self, cell):
        return (
                cell in ['NaN', ['NaN'], None, 0]
                or (isinstance(cell, float) and math.isnan(cell))
        )

    def has_meaningful_value(self, cell):
        # Anything that is not NaN/None/['NaN']/empty string/0 is meaningful
        if isinstance(cell, list):
            return any(self.has_meaningful_value(c) for c in cell)
        return (
                cell not in [0, 'NaN', ['NaN'], None, '']
                and not (isinstance(cell, float) and math.isnan(cell))
        )

    def mark_new_entries(self, matrix1, matrix2):
        for class_name, matrix_data in matrix1.items():
            rows = matrix_data["rows"]
            columns = matrix_data["columns"]
            base_matrix = matrix_data["matrix"]
            derived_matrix = matrix2[class_name]["matrix"]

            for i in range(len(rows)):
                for j in range(len(columns)):
                    base_cell = base_matrix[i][j]
                    derived_cell = derived_matrix[i][j]

                    if self.is_nan_cell(base_cell) and self.has_meaningful_value(derived_cell):
                        # Add 'R' to mark the new entry
                        if isinstance(derived_cell, list):
                            if 'R' not in derived_cell:
                                derived_matrix[i][j] = derived_cell + ['R']
                        elif isinstance(derived_cell, str):
                            if 'R' not in derived_cell:
                                derived_matrix[i][j] = f"{derived_cell}, R"
                        else:
                            derived_matrix[i][j] = ['R']

        return matrix2

    def fill_quadrant_IV_of_derived_classes(self, emf_data, derived_class_matrix, output_file, base_class_matrix, empty_matrices):
        """
        Fills Quadrant IV of the derived class matrix using EMF data.
        Ensures that derived class methods accessing their own attributes are correctly marked.
        Quadrant II remains unchanged during this process.
        """

        for class_name, matrix_data in derived_class_matrix.items():
            rows, columns = matrix_data["rows"], matrix_data["columns"]
            if "matrix" not in matrix_data or not matrix_data["matrix"]:
                matrix_data["matrix"] = [[0 for _ in range(len(columns))] for _ in range(len(rows))]
            matrix = matrix_data["matrix"]

            for emf_entry in emf_data:
                method_full, attribute_full, value_type = emf_entry
                method_class, method_name = method_full.split(".", 1)
                attribute_class, attribute_name = attribute_full.split(".", 1)

                if class_name == method_class == attribute_class:
                    possible_methods = [col for col in columns if col.startswith(method_name)]
                    if len(possible_methods) > 1:
                        overridden_method_name = next((col for col in possible_methods if col.endswith("'")),
                                                      method_name)
                    else:
                        overridden_method_name = method_name
                    if overridden_method_name in columns and attribute_name in rows:
                        row_idx = rows.index(attribute_name)
                        col_idx = columns.index(overridden_method_name)
                        matrix[row_idx][col_idx] = value_type
        # Step 2: Detect overridden methods (methods with `'` in their name)
        overridden_methods = {}
        for class_name, matrix_data in derived_class_matrix.items():
            columns = matrix_data["columns"]
            for col in columns:
                if col.endswith("'"):  # Identify overridden methods
                    base_method_name = col[:-1]  # Remove the `'` to get the base method name
                    if class_name not in overridden_methods:
                        overridden_methods[class_name] = []
                    overridden_methods[class_name].append(base_method_name)

        # step 3
        input_matrices = copy.deepcopy(derived_class_matrix)
        emm_data = self.extract_emm_data_for_base_classes(output_file, derived_class_matrix)
        second_derived_class_matrix = self.propagate_through_call_graph(
            matrix_data_dict=derived_class_matrix,
            emm_data=emm_data,
            is_derived=True,
            emf_data=emf_data
        )
        # print(emm_data)
        # # Step 4: Propagate field accesses based on method calls
        # derived_attributes_per_class = defaultdict(set)
        # for class_name, matrix_data in derived_class_matrix.items():
        #     rows = matrix_data["rows"]
        #     derived_attributes_per_class[class_name].update(rows)
        #
        # # === Step 2: Fill direct field accesses (emf_data) ===
        # for class_name, matrix_data in derived_class_matrix.items():
        #     rows, columns = matrix_data["rows"], matrix_data["columns"]
        #
        #     if "matrix" not in matrix_data or not matrix_data["matrix"]:
        #         matrix_data["matrix"] = [[0 for _ in range(len(columns))] for _ in range(len(rows))]
        #     matrix = matrix_data["matrix"]
        #
        #     for emf_entry in emf_data:
        #         method_full, attribute_full, value_type = emf_entry
        #         method_class, method_name = method_full.split(".", 1)
        #         attribute_class, attribute_name = attribute_full.split(".", 1)
        #
        #         if class_name == method_class == attribute_class:
        #             possible_methods = [col for col in columns if col.startswith(method_name)]
        #             if len(possible_methods) > 1:
        #                 overridden_method_name = next((col for col in possible_methods if col.endswith("'")),
        #                                               method_name)
        #             else:
        #                 overridden_method_name = method_name
        #
        #             if overridden_method_name in columns and attribute_name in rows:
        #                 row_idx = rows.index(attribute_name)
        #                 col_idx = columns.index(overridden_method_name)
        #                 matrix[row_idx][col_idx] = value_type
        #
        # # === Step 3: Build call graph from EMM data ===
        # emm_data = self.extract_emm_data_for_base_classes(output_file, derived_class_matrix)
        # print("EMM Data:", emm_data)
        #
        # call_graph = defaultdict(list)
        # for caller_full, callee_full in emm_data:
        #     call_graph[caller_full].append(callee_full)
        #
        # # === Step 4: Find all reachable callees (transitive closure) ===
        # reachable = defaultdict(set)
        #
        # def bfs(start_method):
        #     queue = deque([start_method])
        #     visited = set()
        #     while queue:
        #         method = queue.popleft()
        #         for callee in call_graph.get(method, []):
        #             if callee not in visited:
        #                 visited.add(callee)
        #                 queue.append(callee)
        #     return visited
        #
        # for method in call_graph:
        #     reachable[method] = bfs(method)
        #
        # # === Step 5: Propagate fields through method calls (only Quadrant IV!) ===
        # for class_name, matrix_data in derived_class_matrix.items():
        #     rows = matrix_data["rows"]
        #     columns = matrix_data["columns"]
        #     matrix = matrix_data["matrix"]
        #
        #     derived_fields = set(rows)  # Only fields in the derived class rows!
        #
        #     for caller_full in reachable:
        #         caller_class, caller_method = caller_full.split(".", 1)
        #         if caller_class != class_name:
        #             continue  # Only consider methods inside THIS derived class
        #
        #         # Resolve caller method name inside matrix
        #         possible_caller_methods = [col for col in columns if col.startswith(caller_method)]
        #         if len(possible_caller_methods) > 1:
        #             caller_method_in_matrix = next((col for col in possible_caller_methods if col.endswith("'")),
        #                                            caller_method)
        #         else:
        #             caller_method_in_matrix = caller_method
        #
        #         if caller_method_in_matrix not in columns:
        #             continue
        #
        #         caller_idx = columns.index(caller_method_in_matrix)
        #
        #         for callee_full in reachable[caller_full]:
        #             callee_class, callee_method = callee_full.split(".", 1)
        #
        #             # 🛑 CAREFUL: skip callee from a different class
        #             if callee_class != caller_class:
        #                 continue
        #
        #             # Resolve callee method name
        #             possible_callee_methods = [col for col in columns if col.startswith(callee_method)]
        #             if len(possible_callee_methods) > 1:
        #                 callee_method_in_matrix = next(
        #                     (col for col in possible_callee_methods if not col.endswith("'")), callee_method)
        #             else:
        #                 callee_method_in_matrix = callee_method
        #
        #             if callee_method_in_matrix not in columns:
        #                 continue
        #
        #             callee_idx = columns.index(callee_method_in_matrix)
        #
        #             # --- ONLY propagate derived fields ---
        #             for row_idx, field_name in enumerate(rows):
        #                 if field_name not in derived_fields:
        #                     continue  # Field does not belong to derived class, SKIP
        #
        #                 callee_value = matrix[row_idx][callee_idx]
        #                 caller_value = matrix[row_idx][caller_idx]
        #
        #                 if callee_value and callee_value != 'NaN':
        #                     if caller_value and caller_value != 'NaN':
        #                         # === Merge caller + callee ===
        #                         merged = ''
        #                         for char in str(caller_value) + str(callee_value):
        #                             if char not in merged:
        #                                 merged += char
        #                         matrix[row_idx][caller_idx] = merged
        #                     else:
        #                         matrix[row_idx][caller_idx] = callee_value

        # empty_matrices = self.create_empty_matrix_for_all_classes(base_class_matrix, derived_class_matrix)
        # second_derived_class_matrix = self.propagate_values_based_on_emm(derived_class_matrix, empty_matrices, emm_data)
        # step 4
        union_of_dums = self.mark_new_entries(input_matrices, second_derived_class_matrix)
        # u_1 = self.extract_nonzero_columns(derived_class_matrix)
        # related_pairs_base_class = self.find_related_columns_for_base_classes(u_1, emm_data)
        # filtered_pairs = self.filter_related_pairs(derived_class_matrix, related_pairs_base_class)
        # print("666", filtered_pairs)
        # emf_matches = self.match_emf_data(derived_class_matrix, emf_data, empty_matrices)
        # print(emf_matches)
        # updated_final_list = self.update_final_list_based_on_filtered_pairs(emf_matches, filtered_pairs)
        # print("****" , updated_final_list)
        # union_of_dums = self.create_union_of_dums(derived_class_matrix, second_derived_class_matrix, updated_final_list)
        print(derived_class_matrix)
        print(second_derived_class_matrix)
        print(union_of_dums)
        return union_of_dums

    def fill_quadrant_III_of_derived_classes(self, output_file, derived_class_matrix, inheritance_map, base_class_matrix):
        """
        Fills Quadrant III of the derived class matrix using EMF data.
        Quadrant III represents the usage relationship between data members of the derived class
        and the methods inherited from the base class.
        """
        # Step 1: Extract field-method relations from Quadrant IV
        method_field_relations = {}  # {derived_class: {overridden_method: [fields]}}
        overridden_methods = {}

        for class_name, matrix_data in derived_class_matrix.items():
            rows, columns, matrix = matrix_data["rows"], matrix_data["columns"], matrix_data["matrix"]

            method_field_relations[class_name] = {}
            overridden_methods[class_name] = []

            for col_idx, col in enumerate(columns):
                if col.endswith("'"):  # Overridden method indicator
                    base_method_name = col[:-1]  # Remove `'` to get the base method name
                    overridden_methods[class_name].append(base_method_name)
                    accessed_fields = {}  # Reset for each method

                    # Check Quadrant IV for fields related to this overridden method
                    for row_idx, row in enumerate(rows):
                        relation_type = matrix[row_idx][col_idx]  # The value itself is the relation type
                        if relation_type != 0:  # If there is a field-method relation
                            accessed_fields[row] = relation_type  # Store relation type

                    if accessed_fields:  # Only store if there are actual field accesses
                        method_field_relations[class_name][base_method_name] = accessed_fields

        # print("Derived method-field relations:", method_field_relations)

        # Step 2: Identify base class methods calling overridden methods
        for child_class, parent_classes in inheritance_map.items():
            for parent_class in parent_classes:
                if parent_class in base_class_matrix:
                    emm_data = self.extract_emm_data_for_base_classes(output_file, base_class_matrix)
                    for caller, called in emm_data:
                        for class_name, methods in overridden_methods.items():
                            if class_name == child_class:  # Only consider the current child class
                                called_name = called.split(".")[1]
                                caller_name = caller.split(".")[1]
                                if called_name in methods:
                                    # print(f"Overriden method {called_name} called by {caller_name} in base class")
                                    # Step 3: Update Quadrant III (Base class method → Derived class fields)
                                    # Ensure you are accessing the relevant fields from method_field_relations
                                    if called_name in method_field_relations[class_name]:
                                        accessed_fields = method_field_relations[class_name][called_name]
                                        for class_name, matrix_data in derived_class_matrix.items():
                                            rows, columns, matrix = matrix_data["rows"], matrix_data["columns"], matrix_data["matrix"]
                                            if caller_name in columns:
                                                caller_col_idx = columns.index(caller_name)

                                                # Update Quadrant III with the relations
                                                for field, relation_type in accessed_fields.items():
                                                    if field in rows:
                                                        row_idx = rows.index(field)
                                                    # Copy relation
                                                        matrix[row_idx][caller_col_idx] = relation_type
        return derived_class_matrix

    def fill_quadrant_I_of_derived_classes(self, output_file, emf_data, derived_class_matrix, inheritance_map):
        """
        Quadrant I, represents the relationship between member functions of the derived class and
        the inherited data members from the base class.
        If a newly defined member function m-derived manipulates a data member of the base class directly,
        then the appropriate type of data member usage is marked in the corresponding box of the MaDUM.
        Similarly, if a newly defined member function m-derived calls an inherited member function m-base of
        the base class, then the column of m-base is unioned with the column of m-derived and
        the result is stored in the column of m-derived.
        This means that all data members used by m-base are also being used by m-derived.
        """
        # Step 1: Check direct field accesses in derived methods
        for class_name, matrix_data in derived_class_matrix.items():
            rows, columns = matrix_data["rows"], matrix_data["columns"]
            if "matrix" not in matrix_data or not matrix_data["matrix"]:
                matrix_data["matrix"] = [[0 for _ in range(len(columns))] for _ in range(len(rows))]
            matrix = matrix_data["matrix"]
            for emf_entry in emf_data:
                method_full, field_full, value_type = emf_entry
                method_class, method_name = method_full.split(".", 1)
                field_class, field_name = field_full.split(".", 1)
                for child_class, parent_classes in inheritance_map.items():
                    for parent_class in parent_classes:
                        if child_class == method_class and parent_class == field_class:
                            if method_name in columns and field_name in rows:
                                row_idx = rows.index(field_name)
                                col_idx = columns.index(method_name)
                                matrix[row_idx][col_idx] = value_type

                        # Step 2: Propagate field usage from base methods to derived methods
                        emm_data = self.extract_emm_data_for_base_classes(output_file, derived_class_matrix)
                        for caller, called in emm_data:
                            caller_class, caller_name = caller.split(".", 1)
                            called_class, called_name = called.split(".", 1)
                            if caller_class == child_class and called_class == parent_class:
                                if caller_name in columns and field_class == method_class:
                                    row_idx = rows.index(field_name)
                                    col_idx = columns.index(caller_name)
                                    matrix[row_idx][col_idx] = value_type

        return derived_class_matrix

    def get_updated_matrix(self):
        return self.derived_class_matrix

    import math

    def compute_test_cases_from_madum(self, madum_matrix):
        """
        Compute the total number of test cases required to test a given class from a MaDUM matrix,
        assuming there is only one slice.

        :param madum_matrix: The MaDUM matrix containing method classifications and the 'Total' row.
        :return: Total number of test cases.
        """
        if not madum_matrix:
            return 0  # Handle empty matrix case
        total_test_cases = 0  # Accumulate total across all classes
        # Initialize counts for C, R, O, T
        c = r = o = t = 0
        for class_name, matrix_data in madum_matrix.items():
            rows, columns = matrix_data["rows"], matrix_data["columns"]
            matrix = matrix_data["matrix"]
            row_idx = rows.index('Total')
            for col_idx, col in enumerate(columns):
                value = matrix[row_idx][col_idx]
                # Split the value (if it contains multiple values like 't', 'r', etc.)
                value_parts = [v.strip() for v in value.split(',')]  # Remove extra spaces
                c += value_parts.count('C')
                r += value_parts.count('R')
                o += value_parts.count('O')
                t += value_parts.count('T')
            # Compute total test cases
            total = c + r + o + (c * math.factorial(t))
            total_test_cases += total  # Add to the overall total
        return total_test_cases

    # def create_madum_from_fifth_level(self, fifth_level_dum_with_conditions, inheritance_map,emf_data):
    #     madum = {}
    #
    #     for class_name, matrix_data in fifth_level_dum_with_conditions.items():
    #         rows = matrix_data["rows"]
    #         columns = matrix_data["columns"]
    #         fifth_matrix_data = matrix_data["matrix"]
    #
    #         if class_name in inheritance_map:  # If the class has a parent
    #             parent_class = inheritance_map[class_name][0]  # Assuming single inheritance for now
    #             if parent_class in madum:  # Ensure parent `madum` exists
    #                 parent_madum = madum[parent_class]["matrix"]
    #                 parent_rows = madum[parent_class]["rows"]
    #                 parent_columns = madum[parent_class]["columns"]
    #
    #                 # Identify new rows and columns in the child class
    #                 new_rows = [row for row in rows if row not in parent_rows]
    #                 new_columns = [col for col in columns if col not in parent_columns]
    #
    #                 # Use the helper function to expand the matrix
    #                 madum[class_name] = self.expand_madum_for_inheritance(
    #                     parent_madum, parent_rows, parent_columns, new_rows, new_columns
    #                 )
    #             else:
    #                 madum[class_name] = {"rows": rows, "columns": columns, "matrix": fifth_matrix_data}
    #         else:
    #             madum[class_name] = {"rows": rows, "columns": columns, "matrix": fifth_matrix_data}
    #
    #     return madum

    # def update_inherited_classes_with_madum(self, madum, inherited_classes, inheritance_map):
    #     print("......", inherited_classes)
    #     print("*******", inheritance_map)
    #     updated_inherited_classes = copy.deepcopy(inherited_classes)
    #     for child_class, parent_classes in inheritance_map.items():
    #         for parent_class in parent_classes:
    #             if parent_class in madum and child_class in inherited_classes:
    #                 parent_matrix = madum[parent_class]
    #                 child_matrix = updated_inherited_classes[child_class]
    #
    #                 parent_rows, parent_columns, parent_values = (
    #                     parent_matrix["rows"],
    #                     parent_matrix["columns"],
    #                     parent_matrix["matrix"],
    #                 )
    #                 child_rows, child_columns = (
    #                     child_matrix["rows"],
    #                     child_matrix["columns"],
    #                 )
    #
    #                 if "matrix" not in child_matrix or not child_matrix["matrix"]:
    #                     child_matrix["matrix"] = [[0 for _ in range(len(child_columns))] for _ in
    #                                               range(len(child_rows))]
    #
    #                 for i, row in enumerate(child_rows):
    #                     if row in parent_rows:
    #                         parent_row_idx = parent_rows.index(row)
    #                         for j, col in enumerate(child_columns):
    #                             if col in parent_columns:
    #                                 parent_col_idx = parent_columns.index(col)
    #                                 child_matrix["matrix"][i][j] = parent_values[parent_row_idx][parent_col_idx]
    #
    #     return updated_inherited_classes
    #
    # def update_inherited_matrices_with_emf(self, updated_inherited_matrices, emf_data):
    #     updated_matrices = copy.deepcopy(updated_inherited_matrices)
    #     for class_name, matrix_data in updated_matrices.items():
    #         rows, columns = matrix_data["rows"], matrix_data["columns"]
    #         if "matrix" not in matrix_data or not matrix_data["matrix"]:
    #             matrix_data["matrix"] = [[0 for _ in range(len(columns))] for _ in range(len(rows))]
    #         matrix = matrix_data["matrix"]
    #         for emf_entry in emf_data:
    #             method_full, attribute_full, value_type = emf_entry
    #             method_class, method_name = method_full.split(".", 1)
    #             attribute_class, attribute_name = attribute_full.split(".", 1)
    #             if class_name == method_class == attribute_class:
    #                 possible_methods = [col for col in columns if col.startswith(method_name)]
    #                 if len(possible_methods) > 1:
    #                     overridden_method_name = next((col for col in possible_methods if col.endswith("'")),
    #                                                   method_name)
    #                 else:
    #                     overridden_method_name = method_name
    #                 if overridden_method_name in columns and attribute_name in rows:
    #                     row_idx = rows.index(attribute_name)
    #                     col_idx = columns.index(overridden_method_name)
    #                     matrix[row_idx][col_idx] = value_type
    #     return updated_matrices
    #
    # def analyze_calls(self, emm_data):
    #     for inner_list in emm_data:
    #         if isinstance(inner_list, list) and inner_list:  # Ensure it's a list and not empty
    #             method_call_str = inner_list[0]  # Extract the string
    #             class_name, method_with_params = method_call_str.split(".")
    #             method_name = method_with_params.split("(")[0]  # Remove parentheses
    #             print(f"Class: {class_name}, Method: {method_name}")
    #
    #     # Find relevant methods
    #     print("........", emm_data)

    def expand_madum_for_inheritance(self, madum, inherited_classes, inheritance_map, emf_data):
        updated_inherited_classes = copy.deepcopy(inherited_classes)
        """
        Expands the madum matrix for an inherited class by creating a four-quadrant structure.

        Args:
            parent_madum (list): The parent's madum matrix.
            parent_rows (list): The rows of the parent class.
            parent_columns (list): The columns of the parent class.
            new_rows (list): New rows (fields) added in the child class.
            new_columns (list): New columns (methods) added in the child class.

        Returns:
            dict: A dictionary containing the updated madum matrix, rows, and columns.
        """
        # total_rows = len(parent_rows) + len(new_rows)
        # total_columns = len(parent_columns) + len(new_columns)

        # Initialize the new madum matrix with zeros
        # new_madum_matrix = [[0] * total_columns for _ in range(total_rows)]
        # Fill top-right (Quadrate II)
        print("start filling quadrant II")
        for child_class, parent_classes in inheritance_map.items():
            for parent_class in parent_classes:
                if parent_class in madum and child_class in inherited_classes:
                    parent_matrix = madum[parent_class]
                    child_matrix = updated_inherited_classes[child_class]

                    parent_rows, parent_columns, parent_values = (
                        parent_matrix["rows"],
                        parent_matrix["columns"],
                        parent_matrix["matrix"],
                    )
                    child_rows, child_columns = (
                        child_matrix["rows"],
                        child_matrix["columns"],
                    )

                    if "matrix" not in child_matrix or not child_matrix["matrix"]:
                        child_matrix["matrix"] = [[0 for _ in range(len(child_columns))] for _ in
                                                  range(len(child_rows))]

                    for i, row in enumerate(child_rows):
                        if row in parent_rows:
                            parent_row_idx = parent_rows.index(row)
                            for j, col in enumerate(child_columns):
                                if col in parent_columns:
                                    parent_col_idx = parent_columns.index(col)
                                    child_matrix["matrix"][i][j] = parent_values[parent_row_idx][parent_col_idx]
        # Fill quadrate 4 (similar to `update_inherited_matrices_with_emf`)
        # for class_name, matrix_data in updated_inherited_classes.items():
        #     rows, columns = matrix_data["rows"], matrix_data["columns"]
        #     if "matrix" not in matrix_data or not matrix_data["matrix"]:
        #         matrix_data["matrix"] = [[0 for _ in range(len(columns))] for _ in range(len(rows))]
        #     matrix = matrix_data["matrix"]
        #
        #     for emf_entry in emf_data:
        #         method_full, attribute_full, value_type = emf_entry
        #         method_class, method_name = method_full.split(".", 1)
        #         attribute_class, attribute_name = attribute_full.split(".", 1)
        #
        #         if class_name == method_class == attribute_class:
        #             possible_methods = [col for col in columns if col.startswith(method_name)]
        #             if len(possible_methods) > 1:
        #                 overridden_method_name = next((col for col in possible_methods if col.endswith("'")),
        #                                               method_name)
        #             else:
        #                 overridden_method_name = method_name
        #             if overridden_method_name in columns and attribute_name in rows:
        #                 row_idx = rows.index(attribute_name)
        #                 col_idx = columns.index(overridden_method_name)
        #                 matrix[row_idx][col_idx] = value_type
        # # Step 2: Detect overridden methods (methods with `'` in their name)
        # overridden_methods = {}
        # for class_name, matrix_data in updated_inherited_classes.items():
        #     columns = matrix_data["columns"]
        #     for col in columns:
        #         if col.endswith("'"):  # Identify overridden methods
        #             base_method_name = col[:-1]  # Remove the `'` to get the base method name
        #             if class_name not in overridden_methods:
        #                 overridden_methods[class_name] = []
        #             overridden_methods[class_name].append(base_method_name)

        return updated_inherited_classes


def main():
    # Part 1: ECG Extraction
    path = "C:/Users/98910/Desktop/test_ECG2"
    udb_path = create_understand_database(path, path)
    output_file = "ecg_output_with_categories.json"
    output_folder = "ecg_graphs"

    ecg_extractor = ECGExtractor(udb_path)
    db = ecg_extractor.open_udb()
    if db:
        ecg = ecg_extractor.extract_ecg_with_categories()
        ecg_extractor.save_ecg_to_file(ecg, output_file)
        ecg_extractor.visualize_ecg(ecg, output_folder)
        db.close()

    # Part 2: Matrix Processing
    with open(output_file, 'r') as file:
        json_input = file.read()

    processor = MatrixProcessor()
    emf_data = processor.extract_emf_data(json_input)
    base_class_matrix, derived_class_matrix, inheritance_map = processor.process_json_and_create_matrices(json_input)
    empty_matrices = processor.create_empty_matrix_for_all_classes(base_class_matrix, derived_class_matrix)
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', None)

    processor.draw_matrices_with_pandas(empty_matrices, "Empty Matrices for All Classes")
    emf_matches = processor.match_emf_data_for_base_classes(base_class_matrix, emf_data, empty_matrices)
    print("0", emf_matches)
    first_level_dum = processor.update_matrix(empty_matrices)
    first_level_dum_for_base_class = {
        class_name: matrix_data
        for class_name, matrix_data in first_level_dum.items()
        if class_name in base_class_matrix
    }
    processor.draw_matrices_with_pandas(first_level_dum_for_base_class, "First Level DUM For Base Classes")
    input_matrices = copy.deepcopy(first_level_dum_for_base_class)
    emm_data = processor.extract_emm_data_for_base_classes(output_file, base_class_matrix)
    updated_matrices = processor.propagate_values_based_on_emm(first_level_dum_for_base_class,empty_matrices,emm_data)
    processor.draw_matrices_with_pandas(updated_matrices, "Second Level DUM For Base Classes")
    print("-", input_matrices)
    print("-", updated_matrices)
    union_of_dums = processor.mark_new_entries(input_matrices, updated_matrices)
    # u_1 = processor.extract_nonzero_columns(first_level_dum)
    # related_pairs_base_class = processor.find_related_columns_for_base_classes(u_1, emm_data)
    # print("1",  related_pairs_base_class)
    # filtered_pairs = processor.filter_related_pairs(first_level_dum, related_pairs_base_class)
    # print("2", filtered_pairs)
    # updated_final_list = processor.update_final_list_based_on_filtered_pairs(emf_matches, filtered_pairs)
    # print("3", updated_final_list)
    # union_of_dums = processor.create_union_of_dums(base_class_matrix, updated_matrices, updated_final_list)
    print(union_of_dums)
    processor.draw_matrices_with_pandas(union_of_dums, "Union of DUMs For Base Classes")

    madum = processor.create_madum(union_of_dums)
    processor.draw_matrices_with_pandas(madum, "MaDum Matrix For Base Classes")

    number_of_test_case = processor.compute_test_cases_from_madum(madum)
    print("Total test cases required for testing a base class:", number_of_test_case)

    quadrant_ii = processor.fill_quadrant_II_of_derived_classes(madum, derived_class_matrix, inheritance_map)
    processor.draw_matrices_with_pandas(quadrant_ii, "Fill Quadrant II of Derived Classes")

    quadrant_iv = processor.fill_quadrant_IV_of_derived_classes(emf_data, derived_class_matrix, output_file, base_class_matrix, empty_matrices)
    processor.draw_matrices_with_pandas(quadrant_iv, "Fill Quadrant IV of Derived Classes")

    quadrant_iii = processor.fill_quadrant_III_of_derived_classes(output_file, derived_class_matrix, inheritance_map,
                                                                  base_class_matrix)
    processor.draw_matrices_with_pandas(quadrant_iii, "Fill Quadrant III of Derived Classes")

    quadrant_i = processor.fill_quadrant_I_of_derived_classes(output_file, emf_data, derived_class_matrix,
                                                              inheritance_map)
    processor.draw_matrices_with_pandas(quadrant_i, "Fill Quadrant I of Derived Classes")


if __name__ == "__main__":
    main()
