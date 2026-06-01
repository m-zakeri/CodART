import os
import sys

os.add_dll_directory("C:\\Program Files\\SciTools\\bin\\pc-win64\\")
sys.path.append("C:\\Program Files\\SciTools\\bin\\pc-win64\\python")
import understand as und
import networkx as nx
import pandas as pd

def create_mdg(udb_path, output_csv='C:/Users/98910/Desktop/MDG.csv'):
    # Open Understand database
    db = und.open(udb_path)

    # Initialize a directed graph for the MDG
    G = nx.DiGraph()

    # Extract module-level dependencies
    for file_ent in db.ents("File"):
        file_name = file_ent.longname()
        # Find dependencies (calls, includes, uses, etc.)
        for ref in file_ent.refs("use, call, include, import"):
            target = ref.ent().longname()
            # Add an edge from the source file to the target file
            G.add_edge(file_name, target, relation=ref.kindname())

    # Convert graph to pandas DataFrame
    edges = []
    for u, v, data in G.edges(data=True):
        edges.append({
            "From Class": u,
            "To Class": v,
            "Relation": data.get('relation', 'unknown')
        })

    # Save the MDG as a CSV
    df = pd.DataFrame(edges)
    df.to_csv(output_csv, index=False)
    print(f"Modular Dependency Graph saved to: {output_csv}")

    # Close the database
    db.close()

# Run the function
if __name__ == "__main__":
    # Update with your .udb file path
    udb_file = r"C:\Users\98910\projects\udb\jfreechart-master.und"
    create_mdg(udb_file)
