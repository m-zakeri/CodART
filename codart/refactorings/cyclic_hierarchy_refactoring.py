# save as detect_cyclic_hierarchy.py
# Requirements:
#   pip install antlr4-python3-runtime networkx
# Also: generate Java parser with ANTLR (Java.g4 / Java8.g4) so you have JavaLexer, JavaParser, JavaParserListener

import os
import sys
from antlr4 import FileStream, CommonTokenStream, ParseTreeWalker
# from JavaLexer import JavaLexer
# from JavaParser import JavaParser
import networkx as nx
from collections import defaultdict

# --- Replace these imports with your generated ANTLR parser modules ---
# from Java8Lexer import Java8Lexer
# from Java8Parser import Java8Parser
# from Java8ParserListener import Java8ParserListener

# For demonstration I'll refer to them generically as JavaLexer/JavaParser/JavaParserListener
# Replace names below with the classes produced by your ANTLR run.

class CollectingListener(ParseTreeWalker.__class__): pass  # placeholder (we will implement below)


# Concrete listener: collects classes, extends, and some type references
from antlr4 import ParseTreeListener

class JavaProjectListener(ParseTreeListener):
    def __init__(self, tokens):
        self.package = None
        self.imports = []  # list of import strings for basic resolution
        self.current_class = None
        self.class_stack = []
        self.classes = set()
        self.class_to_fqn = {}  # shortname -> fqn (last seen)
        self.inheritance = defaultdict(list)  # child -> [parent,...]
        self.dep_edges = set()  # (from, to)
        # For local variable typing we collect locals inside method: map current class -> varname->type
        self.local_var_types = defaultdict(dict)
        self.field_types = defaultdict(list)  # class -> [type,...]
        self.tokens = tokens

    # --- Example hooks for typical rules in Java grammar ---
    # The actual method names depend on grammar (Java8ParserListener etc.)
    # Replace these following methods with the correct listener method names from your generated listener.

    # Called when entering a package declaration
    def enterPackageDeclaration(self, ctx):
        # ctx.qualifiedName().getText() or similar depending on grammar
        try:
            pkg = ctx.qualifiedName().getText()
            self.package = pkg
        except Exception:
            pass

    def enterImportDeclaration(self, ctx):
        try:
            imp = ctx.qualifiedName().getText()
            self.imports.append(imp)
        except Exception:
            pass

    def enterClassDeclaration(self, ctx):
        # grammar dependent. Commonly ctx.IDENTIFIER().getText()
        # Also handle nested classes: push current_class
        name = ctx.IDENTIFIER().getText()
        fqn = f"{self.package}.{name}" if self.package else name
        if self.class_stack:
            # nested class: include outer
            outer = self.class_stack[-1]
            fqn = f"{outer}${name}"
        self.class_stack.append(fqn)
        self.current_class = fqn
        self.classes.add(fqn)
        self.class_to_fqn[name] = fqn

        # check extends
        if ctx.typeType() is not None and ctx.typeType().getText():
            parent_text = ctx.typeType().getText()
            parent_fqn = self._resolve_type_to_fqn(parent_text)
            if parent_fqn:
                self.inheritance[fqn].append(parent_fqn)
                self.dep_edges.add((fqn, parent_fqn))  # class depends on parent type

    def exitClassDeclaration(self, ctx):
        self.class_stack.pop()
        self.current_class = self.class_stack[-1] if self.class_stack else None

    def enterFieldDeclaration(self, ctx):
        # fieldDeclaration -> typeType variableDeclarators
        try:
            typ = ctx.typeType().getText()
            typ_fqn = self._resolve_type_to_fqn(typ)
            if self.current_class and typ_fqn:
                self.field_types[self.current_class].append(typ_fqn)
                self.dep_edges.add((self.current_class, typ_fqn))
        except Exception:
            pass

    def enterLocalVariableDeclaration(self, ctx):
        # similar to field but inside method - record local var types for earlier basic inference
        try:
            typ = ctx.typeType().getText()
            declarator = ctx.variableDeclarators().variableDeclarator(0)
            name = declarator.variableDeclaratorId().getText()
            if self.current_class:
                self.local_var_types[self.current_class][name] = self._resolve_type_to_fqn(typ)
        except Exception:
            pass

    def enterClassOrInterfaceType(self, ctx):
        # This rule appears when a type is referenced (e.g., in method call qualifiers like ClassName.foo)
        # The exact hook depends on grammar; this is an example to catch explicit qualified type usage.
        pass

    def enterMethodCall(self, ctx):
        # grammar-specific: detect qualified method calls like SomeUtil.foo() or a.b()
        # If there's a primary expression qualifier that is a type name, add dep edge current_class -> qualifierType
        try:
            # naive approach — get text and try to parse qualifier before '('
            txt = ctx.getText()
            # match patterns like TypeName.methodName(...)
            if '.' in txt:
                qualifier = txt.split('.', 1)[0]
                qual_fqn = self._resolve_type_to_fqn(qualifier)
                if qual_fqn and self.current_class:
                    self.dep_edges.add((self.current_class, qual_fqn))
        except Exception:
            pass

    def enterCreator(self, ctx):
        # "new" expression: new SomeClass(...)
        try:
            typ = ctx.createdName().getText()
            fqn = self._resolve_type_to_fqn(typ)
            if self.current_class and fqn:
                self.dep_edges.add((self.current_class, fqn))
        except Exception:
            pass

    # Utility: convert short type text to FQN using imports/package/simple mapping
    def _resolve_type_to_fqn(self, typename):
        if not typename:
            return None
        # strip generics and array parts: List<String>[] -> List
        base = typename.split('<',1)[0].split('[',1)[0]
        base = base.strip()
        # If it's already fully qualified (contains a dot and starts with lowercase package?), return as-is
        if '.' in base and base[0].islower():
            return base
        # If we saw this class name elsewhere, return that FQN
        if base in self.class_to_fqn:
            return self.class_to_fqn[base]
        # check imports
        for imp in self.imports:
            if imp.endswith(f".{base}"):
                return imp
            if imp.endswith(".*"):
                maybe = imp[:-2] + base
                return maybe
        # fallback to package
        if self.package:
            return f"{self.package}.{base}"
        return base  # last resort: return simple name

# ---------- Graph building & smell detection ----------

def walk_and_collect(filepaths, lexer_cls, parser_cls, listener_cls):
    listener = listener_cls(None)
    for path in filepaths:
        stream = FileStream(path, encoding='utf-8', errors="error")
        lexer = lexer_cls(stream)
        tokens = CommonTokenStream(lexer)
        parser = parser_cls(tokens)
        tree = parser.compilationUnit()  # grammar-dependent starting rule
        listener.tokens = tokens
        walker = ParseTreeWalker()
        walker.walk(listener, tree)
    return listener

def build_dependency_graph(listener):
    G = nx.DiGraph()
    for c in listener.classes:
        G.add_node(c)
    for a,b in listener.dep_edges:
        G.add_node(a); G.add_node(b)
        G.add_edge(a,b)
    return G

def build_inheritance_pairs(listener):
    # Given listener.inheritance: child -> [parents...]
    # compute ancestry map: for each ancestor S, list descendants T
    ancestry = defaultdict(set)
    for child, parents in listener.inheritance.items():
        for p in parents:
            ancestry[p].add(child)
            # also include transitive children by walking up later
    # Expand transitively
    changed=True
    while changed:
        changed=False
        for parent, children in list(ancestry.items()):
            newset = set(children)
            for ch in list(children):
                if ch in ancestry:
                    for gch in ancestry[ch]:
                        if gch not in newset:
                            newset.add(gch)
                            changed=True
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
                    for path in nx.all_simple_paths(dep_graph, supertype, subtype, cutoff=10):
                        findings.append({
                            'supertype': supertype,
                            'subtype': subtype,
                            'path': path
                        })
            except nx.NetworkXNoPath:
                pass
    return findings

# ---------- Example usage ----------
if __name__ == "__main__":
    # Replace the following with the actual class names produced by your antlr run
    from codart.gen.JavaLexer import JavaLexer
    from codart.gen.JavaParserLabeled import JavaParserLabeled
    from codart.gen.JavaParserListener import JavaParserListener  # or Java8ParserListener etc.

    # Provide a list of .java file paths (walk a directory)
    java_files = []
    root = r"C:\Users\98910\Desktop\CyclicHierarchyExample\src"
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            if fn.endswith(".java"):
                java_files.append(os.path.join(dirpath, fn))

    listener = walk_and_collect(java_files, JavaLexer, JavaParserLabeled, JavaProjectListener)
    dep_graph = build_dependency_graph(listener)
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
