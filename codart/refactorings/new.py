# detect_cyclic_hierarchy.py
# Requirements:
#   pip install antlr4-python3-runtime networkx
# Also: generate Java8 parser/lexer with ANTLR4
#   antlr4 -Dlanguage=Python3 Java8.g4 -listener -visitor

import os
import sys
from antlr4 import *
import networkx as nx
from collections import defaultdict

# Replace these with your generated ANTLR parser classes
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener


class JavaProjectListener(JavaParserLabeledListener):
    def __init__(self):
        self.package = None
        self.imports = []
        self.current_class = None
        self.class_stack = []
        self.classes = set()
        self.class_to_fqn = {}
        self.inheritance = defaultdict(list)  # child -> [parents]
        self.dep_edges = set()  # (from, to)
        self.field_types = defaultdict(list)
        self.local_var_types = defaultdict(dict)

    # --- Package / Imports ---
    def enterPackageDeclaration(self, ctx):
        try:
            self.package = ctx.qualifiedName().getText()
        except:
            pass

    def enterImportDeclaration(self, ctx):
        try:
            imp = ctx.qualifiedName().getText()
            self.imports.append(imp)
        except:
            pass

    # --- Class Declaration ---
    def enterClassDeclaration(self, ctx):
        name = ctx.IDENTIFIER().getText()
        fqn = f"{self.package}.{name}" if self.package else name
        if self.class_stack:
            outer = self.class_stack[-1]
            fqn = f"{outer}${name}"
        self.class_stack.append(fqn)
        self.current_class = fqn
        self.classes.add(fqn)
        self.class_to_fqn[name] = fqn

        # handle extends
        if ctx.typeType() is not None:
            parent_text = ctx.typeType().getText()
            parent_fqn = self._resolve_type_to_fqn(parent_text)
            if parent_fqn:
                self.inheritance[fqn].append(parent_fqn)
                self.dep_edges.add((fqn, parent_fqn))

    def exitClassDeclaration(self, ctx):
        self.class_stack.pop()
        self.current_class = self.class_stack[-1] if self.class_stack else None

    # --- Field Declarations ---
    def enterFieldDeclaration(self, ctx):
        try:
            typ = ctx.typeType().getText()
            typ_fqn = self._resolve_type_to_fqn(typ)
            if self.current_class and typ_fqn:
                self.field_types[self.current_class].append(typ_fqn)
                self.dep_edges.add((self.current_class, typ_fqn))
        except:
            pass

    # --- Local Variables ---
    def enterLocalVariableDeclaration(self, ctx):
        try:
            typ = ctx.typeType().getText()
            declarator = ctx.variableDeclarators().variableDeclarator(0)
            name = declarator.variableDeclaratorId().getText()
            if self.current_class:
                self.local_var_types[self.current_class][name] = self._resolve_type_to_fqn(typ)
        except:
            pass

    # --- Static / Qualified Method Calls ---
    def enterExpression(self, ctx):
        # naive static/qualified call detection: ClassName.method(...)
        try:
            txt = ctx.getText()
            if '.' in txt and '(' in txt:
                qualifier = txt.split('.', 1)[0]
                qual_fqn = self._resolve_type_to_fqn(qualifier)
                if qual_fqn and self.current_class:
                    self.dep_edges.add((self.current_class, qual_fqn))
        except:
            pass

    # --- "new" expressions ---
    def enterCreator(self, ctx):
        try:
            typ = ctx.createdName().getText()
            fqn = self._resolve_type_to_fqn(typ)
            if self.current_class and fqn:
                self.dep_edges.add((self.current_class, fqn))
        except:
            pass

    def enterMethodCall0(self, ctx:JavaParserLabeled.MethodCall0Context):
        try:
            txt = ctx.getText()
            # Only consider calls ending with parentheses
            if '(' in txt and '.' in txt:
                qualifier = txt.split('.', 1)[0]
                qual_fqn = self._resolve_type_to_fqn(qualifier)
                if qual_fqn and self.current_class:
                    self.dep_edges.add((self.current_class, qual_fqn))
        except:
            pass

    # --- Helper: Resolve Type Name to FQN ---
    def _resolve_type_to_fqn(self, typename):
        if not typename:
            return None
        base = typename.split('<', 1)[0].split('[', 1)[0].strip()
        if '.' in base and base[0].islower():
            return base
        if base in self.class_to_fqn:
            return self.class_to_fqn[base]
        for imp in self.imports:
            if imp.endswith(f".{base}"):
                return imp
            if imp.endswith(".*"):
                return imp[:-2] + base
        if self.package:
            return f"{self.package}.{base}"
        return base


# ---------- Graph Construction ----------
def walk_and_collect(filepaths):
    listener = JavaProjectListener()
    for path in filepaths:
        stream = FileStream(path, encoding='utf-8')
        lexer = JavaLexer(stream)
        tokens = CommonTokenStream(lexer)
        parser = JavaParserLabeled(tokens)
        tree = parser.compilationUnit()
        walker = ParseTreeWalker()
        walker.walk(listener, tree)
    return listener


def build_dependency_graph(listener):
    G = nx.DiGraph()
    for c in listener.classes:
        G.add_node(c)
    for a, b in listener.dep_edges:
        G.add_node(a)
        G.add_node(b)
        G.add_edge(a, b)
    return G


def build_inheritance_pairs(listener):
    ancestry = defaultdict(set)
    for child, parents in listener.inheritance.items():
        for p in parents:
            ancestry[p].add(child)
    # transitively
    changed = True
    while changed:
        changed = False
        for parent, children in list(ancestry.items()):
            newset = set(children)
            for ch in list(children):
                if ch in ancestry:
                    for gch in ancestry[ch]:
                        if gch not in newset:
                            newset.add(gch)
                            changed = True
            ancestry[parent] = newset
    return ancestry


def detect_cyclic_hierarchy(listener, dep_graph):
    findings = []
    ancestry = build_inheritance_pairs(listener)
    for supertype, descendants in ancestry.items():
        for subtype in descendants:
            if supertype == subtype:
                continue
            try:
                if nx.has_path(dep_graph, supertype, subtype):
                    for path in nx.all_simple_paths(dep_graph, supertype, subtype, cutoff=20):
                        findings.append({
                            'supertype': supertype,
                            'subtype': subtype,
                            'path': path
                        })
            except nx.NetworkXNoPath:
                pass
    return findings


# ---------- Main ----------
if __name__ == "__main__":
    # Get project root folder from argument or default
    root = r"C:\Users\98910\Desktop\CyclicHierarchyExample\src"
    java_files = []
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            if fn.endswith(".java"):
                java_files.append(os.path.join(dirpath, fn))

    listener = walk_and_collect(java_files)
    dep_graph = build_dependency_graph(listener)

    # DEBUG: print all edges
    print("=== Dependency Edges ===")
    for a, b in listener.dep_edges:
        print(f"{a} -> {b}")
    print("=======================\n")

    findings = detect_cyclic_hierarchy(listener, dep_graph)
    if not findings:
        print("No cyclic-hierarchy smells found.")
    else:
        for f in findings:
            print("SMELL: supertype -> subtype dependency found")
            print("  supertype:", f['supertype'])
            print("  subtype:", f['subtype'])
            print("  path:", " -> ".join(f['path']))
            print()
