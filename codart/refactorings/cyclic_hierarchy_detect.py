# detect_cyclic_hierarchy_understand.py
# Run with the same Python that has Understand installed
from codart.utility.directory_utils import create_understand_database
import understand as und
import os
import sys
from collections import defaultdict
os.add_dll_directory("C:\\Program Files\\SciTools\\bin\\pc-win64\\")
sys.path.append("C:\\Program Files\\SciTools\\bin\\pc-win64\\python")
from collections import defaultdict, deque


def build_graph(db):
    inherits = {}                # subclass -> superclass
    dependencies = defaultdict(set)  # class -> set of other classes it depends on

    # Iterate classes/interfaces
    for ent in db.ents("class, interface"):
        cname = ent.longname()
        if not cname:
            continue

        # --- inheritance edges ---
        for ref in ent.refs("Extend", "Java Class"):
            parent = ref.ent()
            if parent:
                inherits[cname] = parent.longname()

        # --- class-level dependencies ---
        for ref in ent.refs("Couple, DotRef, Create, Use, Set, Typed, Cast, Instantiate", "Java Class"):
            to = ref.ent()
            if to and to.longname() != cname:
                dependencies[cname].add(to.longname())

        # --- method-level dependencies ---
        for func in ent.ents("function"):
            for cref in func.refs("Call", "~Unknown"):
                tofunc = cref.ent()
                if tofunc:
                    parent = tofunc.parent()
                    if parent and parent.kind().lower() in ("class", "interface"):
                        dependencies[cname].add(parent.longname())

    return inherits, dependencies

def find_cyclic_hierarchy(inherits, dependencies):
    smells = []

    def reaches(src, target):
        visited = set()
        stack = [src]
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            # dependencies
            for dep in dependencies.get(node, []):
                if dep == target:
                    return True
                if dep not in visited:
                    stack.append(dep)
            # include subclasses (inheritance edges reversed)
            for sub, sup in inherits.items():
                if sup == node and sub not in visited:
                    stack.append(sub)
        return False

    for subclass, superclass in inherits.items():
        if superclass and reaches(superclass, subclass):
            smells.append((superclass, subclass))
    return smells

def main():
    path = r"C:\Users\98910\Desktop\CyclicHierarchyExample\src"
    udb_path = create_understand_database(path, path)
    db = und.open(udb_path)
    inherits, dependencies = build_graph(db)

    print("inherit map (subclass -> superclass):")
    for k,v in inherits.items():
        print(f"  {k} -> {v}")
    print("\ndependencies (sample):")
    for k in list(dependencies.keys())[:30]:
        print(f"  {k}: {list(dependencies[k])[:8]}")

    smells = find_cyclic_hierarchy(inherits, dependencies)
    if smells:
        print("\n=== Cyclic Hierarchy Smells Detected ===")
        for s, sub in smells:
            print(f"  {s} <-> {sub}")
    else:
        print("\nNo cyclic hierarchy smells found.")

if __name__ == "__main__":
    main()
