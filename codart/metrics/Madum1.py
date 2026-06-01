import os
import sys
import json
from graphviz import Digraph
from codart.utility.directory_utils import create_understand_database

os.add_dll_directory("C:\\Program Files\\SciTools\\bin\\pc-win64\\")
sys.path.append("C:\\Program Files\\SciTools\\bin\\pc-win64\\python")
import understand as und


# Open Understand Project
def open_udb(udb_path):
    try:
        return und.open(udb_path)
    except und.UnderstandError as e:
        print(f"Error opening Understand database: {e}")
        return None


# Extract Methods and Fields from a Class
def extract_class_members(class_entity):
    methods, fields = [], {}

    for member in class_entity.ents("Define", "Java Variable"):
        fields[member.longname()] = member  # Store fields as a dictionary

    for member in class_entity.ents("Define", "Java Method"):
        method_id = f"{member.longname()}({member.parameters()})"
        methods.append((member, method_id))

    return methods, fields


# Categorize Methods Based on Field Interactions
def categorize_method(method, fields):
    method_name = method.longname()
    relations = {}

    # Constructor Detection
    if method.kind().check("Constructor"):
        relations[method_name] = {"relation": "c", "fields": ""}
        return relations

    # Identify field accesses
    accessed_fields = {ref.ent().longname(): ref.ent() for ref in method.refs("Use", "Variable") if ref.ent() in fields.values()}
    modified_fields = {ref.ent().longname(): ref.ent() for ref in method.refs("Set, Modify", "Variable") if ref.ent() in fields.values()}
    returned_fields = {ref.ent().longname(): ref.ent() for ref in method.refs("Return", "Variable") if ref.ent() in fields.values()}

    # Determine relation type
    for field_name, field in accessed_fields.items():
        if field in modified_fields:
            relation = "t"  # Transformer (modifies field)
        elif field in returned_fields:
            relation = "r"  # Reporter (returns field without modifying)
        else:
            relation = "o"  # Other (only reads field, no modification)

        if method_name not in relations:
            relations[method_name] = {"relation": relation, "fields": []}
        relations[method_name]["fields"].append(field_name)

    return relations


# Extract Enhanced Call Graph (ECG) with Categorization
def extract_ecg_with_categories(db):
    ecg = {}

    for class_entity in db.ents("Class"):
        if class_entity.library():
            continue  # Skip external classes

        file_ref = class_entity.ref("Definein")
        if not file_ref or not file_ref.file():
            continue  # Skip classes without valid files

        file_path = file_ref.file().longname()
        print(f"Processing class: {class_entity.longname()} in {file_path}")

        methods_with_identifiers, fields = extract_class_members(class_entity)

        M_C = [method_id for _, method_id in methods_with_identifiers]
        F_C = list(fields.keys())

        # Categorize Methods
        method_categories = {}
        Emf = set()
        Emm = set()

        for method, method_id in methods_with_identifiers:
            categorized_relations = categorize_method(method, fields)
            method_categories.update(categorized_relations)

            # Extract method-field relationships with relations
            for method_name, details in categorized_relations.items():
                relation = details["relation"]
                for field in details["fields"]:
                    Emf.add((method_name, field, relation))  # Store with relation type

            # Extract method-method calls
            for ref in method.refs("Call, Extend, Override", "Method"):
                callee = ref.ent()
                callee_id = f"{callee.longname()}({callee.parameters()})"
                if callee in [m for m, _ in methods_with_identifiers]:
                    Emm.add((method_id, callee_id))

        ecg[class_entity.longname()] = {
            "M(C)": M_C,
            "F(C)": F_C,
            "Method Categories": method_categories,
            "Emf": list(Emf),  # Now includes relation type
            "Emm": list(Emm),
        }

    return ecg


# Save ECG Data
def save_ecg_to_file(ecg, output_file):
    with open(output_file, "w") as f:
        json.dump(ecg, f, indent=4)
    print(f"ECG saved to {output_file}")


# Visualize ECG with Graphviz
def visualize_ecg(ecg, output_folder):
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    for class_name, data in ecg.items():
        graph = Digraph(format="png", engine="dot")

        for method in data["M(C)"]:
            subgraph = Digraph(name=f"cluster_{method}")
            subgraph.attr(style="dashed", label=method.split(".")[-1])

            subgraph.node(
                method, shape="circle", style="filled",
                fillcolor="lightblue", label="", fixedsize="true", width="1", height="1",
            )

            # Add field nodes with relation types
            for method_name, field, relation in data["Emf"]:
                if method_name == method:
                    field_label = f"{field} [{relation}]"
                    field_node_id = f"{method}_{field}"
                    subgraph.node(
                        field_node_id, shape="box", style="filled",
                        fillcolor="lightgreen", label=field_label,
                        fixedsize="true", width="1.2", height="1.2", fontsize="8"
                    )
                    subgraph.edge(method, field_node_id, color="orange", style="solid")

            # Add method-method call edges
            for caller, callee in data["Emm"]:
                if caller == method:
                    callee_label = callee.split(".")[-1]
                    subgraph.node(
                        callee, shape="circle", style="filled",
                        fillcolor="lightblue", label=callee_label,
                        fixedsize="true", width="2", height="2", fontsize="10"
                    )
                    subgraph.edge(method, callee, color="blue", style="solid")

            graph.subgraph(subgraph)

        output_file = os.path.join(output_folder, f"{class_name}_ecg")
        graph.render(output_file)
        print(f"Graph for class {class_name} saved to {output_file}.png")


# Main Function
def main():
    path = "C:/Users/98910/Desktop/test_ECG2"
    udb_path = create_understand_database(path, path)
    output_file = "ecg_output_with_categories.json"
    output_folder = "ecg_graphs"

    db = open_udb(udb_path)
    if db:
        ecg = extract_ecg_with_categories(db)
        save_ecg_to_file(ecg, output_file)
        visualize_ecg(ecg, output_folder)
        db.close()


if __name__ == "__main__":
    main()

