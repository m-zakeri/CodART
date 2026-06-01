# #!/usr/bin/env python3
# """
# cyclic_hierarchy_detection_new.py
#
# Detects supertype->subtype dependency smells in Java projects,
# including indirect dependencies through utility classes or other intermediates.
# """
#
# import os
# from collections import defaultdict, deque
# from antlr4 import FileStream, CommonTokenStream, ParseTreeWalker
#
# # Adjust these imports to your generated ANTLR files
# try:
#     from codart.gen.JavaLexer import JavaLexer
#     from codart.gen.JavaParserLabeled import JavaParserLabeled
#     from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener
# except Exception as e:
#     raise ImportError(
#         "Could not import ANTLR-generated Java parser/lexer/listener. "
#         "Make sure they are on PYTHONPATH."
#     ) from e
#
#
# # -----------------------------
# # Model builder
# # -----------------------------
# class ModelBuilder(JavaParserLabeledListener):
#     """
#     Builds a lightweight model of classes, fields, methods, and type references.
#     """
#     def __init__(self):
#         super().__init__()
#         self.classes = {}  # name -> info dict
#         self.current_class = None
#         self.current_method = None
#         self.local_vars = {}
#
#     # ---------------- Class ----------------
#     def enterClassDeclaration(self, ctx):
#         # Extract class name
#         try:
#             name = ctx.IDENTIFIER().getText()
#         except Exception:
#             name = "UnknownClass"
#
#         # Extract superclass if exists
#         sup = None
#         try:
#             ext = ctx.EXTENDS()
#             if ext:
#                 sup = ctx.typeType().getText()
#         except Exception:
#             sup = None
#
#         self.current_class = {
#             "name": name,
#             "super": sup,
#             "fields": {},
#             "methods": {},
#             "type_refs": set(),
#             "allocations": set(),
#             "method_calls": [],
#         }
#
#     def exitClassDeclaration(self, ctx):
#         if self.current_class:
#             # sanity check: ensure type_refs exists
#             self.current_class.setdefault("type_refs", set())
#             self.classes[self.current_class["name"]] = self.current_class
#         self.current_class = None
#
#     # ---------------- Fields ----------------
#     def enterFieldDeclaration(self, ctx):
#         try:
#             t = ctx.typeType().getText()  # get field type
#         except Exception:
#             t = None
#
#         if t:
#             try:
#                 vlist = ctx.variableDeclarators().variableDeclarator()
#                 for v in vlist:
#                     try:
#                         vid = v.variableDeclaratorId().getText()
#                     except Exception:
#                         vid = v.getText().split('=')[0].strip()
#                     if self.current_class and vid:
#                         self.current_class["fields"][vid] = t
#                         self.current_class["type_refs"].add(t)
#             except Exception:
#                 pass
#
#     # ---------------- Methods ----------------
#     def enterMethodDeclaration(self, ctx):
#         try:
#             # Method name
#             mname = ctx.formalParameters().parentCtx.Identifier().getText()  # the parent of formalParameters should have the method name
#
#             # Return type
#             returns = None
#             try:
#                 returns = ctx.typeTypeOrVoid().getText()
#             except Exception:
#                 pass
#
#             # Parameters
#             params = []
#             try:
#                 param_list = ctx.formalParameters()
#                 if param_list:
#                     for param in param_list.formalParameter():
#                         ptype = param.typeType().getText()
#                         pname = param.variableDeclaratorId().getText()
#                         params.append(ptype)
#                         self.local_vars[pname] = ptype
#                         if self.current_class:
#                             self.current_class["type_refs"].add(ptype)
#             except Exception:
#                 pass
#
#             # Store in class
#             if self.current_class:
#                 self.current_class["methods"].setdefault(mname, {"params": params, "returns": returns})
#
#             self.current_method = mname
#         except Exception:
#             self.current_method = None
#
#     def exitMethodDeclaration(self, ctx):
#         self.local_vars = {}
#         self.current_method = None
#
#     # ---------------- Local variables ----------------
#     def enterLocalVariableDeclaration(self, ctx):
#         try:
#             t = ctx.typeType().getText()
#         except Exception:
#             t = None
#
#         if t:
#             try:
#                 vlist = ctx.variableDeclarators().variableDeclarator()
#                 for v in vlist:
#                     try:
#                         vid = v.variableDeclaratorId().getText()
#                     except Exception:
#                         vid = None
#                     if vid:
#                         # register as a local variable
#                         self.local_vars[vid] = t
#                         # also add to class type references
#                         if self.current_class:
#                             self.current_class["type_refs"].add(t)
#             except Exception:
#                 pass
#
#     # ---------------- Object creation ----------------
#     def enterCreator(self, ctx):
#         try:
#             created = None
#             if hasattr(ctx, "createdName") and ctx.createdName():
#                 created = ctx.createdName().getText()
#             else:
#                 created = ctx.getText()
#             if created and self.current_class:
#                 created_type = created.split('(')[0].strip()
#                 self.current_class["refs"].add(created_type)
#         except Exception:
#             pass
#
#     # ---------------- Method calls ----------------
#     def enterMethodInvocation(self, ctx):
#         try:
#             text = ctx.getText()
#         except Exception:
#             text = None
#
#         if not text or not self.current_class:
#             return
#
#         receiver = None
#         method_name = None
#
#         if '.' in text:
#             before_args = text.split('(')[0]
#             parts = before_args.rsplit('.', 1)
#             if len(parts) == 2:
#                 receiver, method_name = parts[0], parts[1]
#             else:
#                 method_name = before_args
#         else:
#             method_name = text.split('(')[0]
#
#         if receiver and receiver[0].isupper():
#             self.current_class["refs"].add(receiver)
#
#
# # -----------------------------
# # Build dependency graphs
# # -----------------------------
# from collections import defaultdict
#
# def build_dep_graph(classes):
#     """
#     Build:
#     - dep_graph: className -> set(of referenced classNames)
#     - inh_map: className -> directSuperclassName (or None)
#     """
#     dep_graph = defaultdict( set)
#     inh_map = {}
#
#     for cname, info in classes.items():
#         refs = info.get("refs", set())  # type references collected in ModelBuilder
#
#         # fields
#         for ftype in info.get("fields", {}).values():
#             refs.add(ftype)
#
#         # methods: parameters and return types
#         for m in info.get("methods", {}).values():
#             for p in m.get("params", []):
#                 refs.add(p)
#             if m.get("returns"):
#                 refs.add(m.get("returns"))
#
#         # allocations
#         refs.update(info.get("allocations", set()))
#
#         # method calls with type-like receiver names
#         for call in info.get("method_calls", []):
#             r = call.get("receiver")
#             if r and r[0].isupper():  # heuristic: looks like a type
#                 refs.add(r)
#
#         # remove self-references
#         if cname in refs:
#             refs.discard(cname)
#
#         # store in dependency graph only classes that exist
#         dep_graph[cname] = set(t for t in refs if t in classes)
#
#         # inheritance
#         if info.get("super"):
#             inh_map[cname] = info.get("super")
#
#     return dep_graph, inh_map
#
#
#
#
# def compute_transitive(dep_graph):
#     trans_dep = defaultdict(set)
#     for cls in dep_graph:
#         visited = set()
#         stack = list(dep_graph[cls])
#         while stack:
#             node = stack.pop()
#             if node not in visited:
#                 visited.add(node)
#                 stack.extend(dep_graph.get(node, []))
#         trans_dep[cls] = visited
#     return trans_dep
#
#
# def detect_smells(classes):
#     dep_graph, inh_map = build_dep_graph(classes)
#     print("Direct dependency graph:")
#     for k, v in dep_graph.items():
#         print(f"  {k}: {v}")
#
#     # dep_graph = build_dep_graph(classes)
#     # print(dep_graph)
#     trans_dep = compute_transitive(dep_graph)
#     print("trans_dep:", trans_dep)
#
#     # build subtype map
#     subtype_map = defaultdict(list)
#     for cls, info in classes.items():
#         if info["super"]:
#             subtype_map[info["super"]].append(cls)
#
#     smells = []
#     for super_cls, sub_list in subtype_map.items():
#         for sub in sub_list:
#             if super_cls in classes and sub in trans_dep.get(super_cls, set()):
#                 smells.append((super_cls, sub, "Supertype depends on its subtype (direct or indirect)"))
#     return smells
#
#
# # -----------------------------
# # Parse helpers
# # -----------------------------
# def parse_java_file(filepath, builder):
#     try:
#         input_stream = FileStream(filepath, encoding='utf-8')
#         lexer = JavaLexer(input_stream)
#         tokens = CommonTokenStream(lexer)
#         parser = JavaParserLabeled(tokens)
#         tree = parser.compilationUnit()
#         walker = ParseTreeWalker()
#         walker.walk(builder, tree)
#     except Exception as e:
#         print(f"[WARN] Failed to parse {filepath}: {e}")
#
#
# def parse_directory(base_dir):
#     builder = ModelBuilder()
#     for root, _, files in os.walk(base_dir):
#         for f in files:
#             if f.endswith(".java"):
#                 parse_java_file(os.path.join(root, f), builder)
#     return builder.classes
#
#
# # -----------------------------
# # Main
# # -----------------------------
# def main():
#     base_dir = r"C:\Users\98910\Desktop\CyclicHierarchyExample\src"
#     print(f"Parsing {base_dir} ...")
#     classes = parse_directory(base_dir)
#     print(f"Found {len(classes)} classes:")
#     for c in classes:
#         print(f"  - {c}")
#
#     smells = detect_smells(classes)
#     if not smells:
#         print("\nDetected smells:\n  NONE")
#     else:
#         print("\nDetected smells:")
#         for s, t, reason in smells:
#             print(f"  {s} -> {t}   ({reason})")
#
#
# if __name__ == "__main__":
#     main()

import os
from collections import defaultdict, deque
from antlr4 import FileStream, CommonTokenStream, ParseTreeWalker

# Adjust imports to your ANTLR-generated files
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener

class ClassModelBuilder(JavaParserLabeledListener):
    def __init__(self):
        super().__init__()
        self.classes = {}  # className -> info
        self.current_class = None
        self.current_method = None
        self.local_vars = {}  # method-level

    # ---------------- Class ----------------
    def enterNormalClassDeclaration(self, ctx):
        try:
            name = ctx.Identifier().getText()
        except Exception:
            name = ctx.getText().split()[0]

        sup = None
        try:
            if ctx.superclass():
                sup = ctx.superclass().getText().replace("extends", "").strip()
        except Exception:
            try:
                sup = ctx.classType(0).getText()
            except Exception:
                sup = None

        self.current_class = {
            "name": name,
            "super": sup,
            "fields": {},  # fieldName -> type
            "methods": {},  # methodName -> {"calls": []}
            "refs": set()
        }

    def exitNormalClassDeclaration(self, ctx):
        if self.current_class:
            self.classes[self.current_class["name"]] = self.current_class
        self.current_class = None

    # ---------------- Fields ----------------
    def enterFieldDeclaration(self, ctx):
        t = None
        try:
            t = ctx.typeType().getText()
        except Exception:
            pass
        if t:
            try:
                vlist = ctx.variableDeclarators().variableDeclarator()
                for v in vlist:
                    vid = v.variableDeclaratorId().getText()
                    self.current_class["fields"][vid] = t
                    self.current_class["refs"].add(t)
            except Exception:
                pass

    # ---------------- Methods ----------------
    def enterMethodDeclaration(self, ctx):
        try:
            mname = ctx.Identifier().getText()
        except Exception:
            mname = "unknown"

        if self.current_class:
            self.current_class["methods"][mname] = {"calls": []}
        self.current_method = mname
        self.local_vars = {}

    def exitMethodDeclaration(self, ctx):
        self.current_method = None
        self.local_vars = {}

    # ---------------- Method Calls ----------------
    def enterMethodInvocation(self, ctx):
        if not self.current_class or not self.current_method:
            return
        try:
            text = ctx.getText()
        except Exception:
            return

        receiver = None
        method_name = None

        if '.' in text:
            before_args = text.split('(')[0]
            parts = before_args.rsplit('.', 1)
            if len(parts) == 2:
                receiver, method_name = parts
            else:
                method_name = before_args
        else:
            method_name = text.split('(')[0]

        full_call = method_name
        if receiver:
            if receiver[0].isupper():
                full_call = f"{receiver}.{method_name}"
            else:
                ftype = self.current_class["fields"].get(receiver)
                if ftype:
                    full_call = f"{ftype}.{method_name}"

        self.current_class["methods"][self.current_method]["calls"].append(full_call)
        if receiver and receiver[0].isupper():
            self.current_class["refs"].add(receiver)

# ---------------- Graph and Smell Detection ----------------
def build_dep_graph(classes):
    dep_graph = defaultdict(set)
    inh_map = {}
    for cname, info in classes.items():
        refs = set()
        for m in info["methods"].values():
            refs.update(m["calls"])
        dep_graph[cname] = set()
        for r in refs:
            if '.' in r:
                cls, _ = r.split('.', 1)
                if cls in classes and cls != cname:
                    dep_graph[cname].add(cls)
        if info.get("super"):
            inh_map[cname] = info.get("super")
    return dep_graph, inh_map

def detect_smells(classes):
    dep_graph, inh_map = build_dep_graph(classes)
    subtype_map = defaultdict(list)
    for cls, info in classes.items():
        if info.get("super"):
            subtype_map[info["super"]].append(cls)
    smells = []
    for super_cls, sub_list in subtype_map.items():
        for sub in sub_list:
            if super_cls in dep_graph and sub in dep_graph[super_cls]:
                smells.append((super_cls, sub, "Supertype directly depends on subtype"))
    return smells

# ---------------- Parse files ----------------
def parse_java_file(filepath, builder):
    try:
        stream = FileStream(filepath, encoding="utf-8")
        lexer = JavaLexer(stream)
        tokens = CommonTokenStream(lexer)
        parser = JavaParserLabeled(tokens)
        tree = parser.compilationUnit()
        walker = ParseTreeWalker()
        walker.walk(builder, tree)
    except Exception as e:
        print(f"[WARN] Failed {filepath}: {e}")

def parse_directory(base_dir):
    builder = ClassModelBuilder()
    for root, _, files in os.walk(base_dir):
        for f in files:
            if f.endswith(".java"):
                parse_java_file(os.path.join(root, f), builder)
    return builder.classes

# ---------------- Main ----------------
if __name__ == "__main__":
    base_dir = r"C:\Users\98910\Desktop\CyclicHierarchyExample\src"
    classes = parse_directory(base_dir)
    print(f"Found {len(classes)} classes:")
    for cname in classes:
        print(" -", cname)
    smells = detect_smells(classes)
    if not smells:
        print("No direct supertype->subtype smells detected.")
    else:
        print("Detected smells:")
        for s, t, reason in smells:
            print(f"{s} --> {t}: {reason}")

