from antlr4 import *
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener
from codart.gen.JavaLexer import JavaLexer
import os
import re

# ======================================================
# Symbol table models
# ======================================================

class Method:
    def __init__(self, name):
        self.name = name
        self.parameters = {}       # var -> type
        self.local_vars = {}       # var -> type
        self.method_calls = []     # (base, method)
        self.field_accesses = []   # (base, field)
        self.return_type = None
        self.static_calls = []     # (class_name, method)

class ClassInfo:
    def __init__(self, name):
        self.name = name
        self.superclass = None
        self.fields = {}           # field -> type
        self.methods = {}
        self.type_references = set()  # types referenced directly

# ======================================================
# Listener (symbol extraction)
# ======================================================

class SymbolTableListener(JavaParserLabeledListener):
    GENERIC_RE = re.compile(r'<(.+?)>')

    def __init__(self):
        self.classes = {}
        self.current_class = None
        self.current_method = None

    # ---------- Class ----------
    def enterClassDeclaration(self, ctx):
        name = ctx.IDENTIFIER().getText()
        self.current_class = ClassInfo(name)
        self.classes[name] = self.current_class
        if ctx.EXTENDS():
            self.current_class.superclass = ctx.typeType().getText()

    def exitClassDeclaration(self, ctx):
        self.current_class = None

    # ---------- Field ----------
    def enterFieldDeclaration(self, ctx):
        if not self.current_class:
            return
        field_type = ctx.typeType().getText()
        for var in ctx.variableDeclarators().variableDeclarator():
            name = var.variableDeclaratorId().IDENTIFIER().getText()
            self.current_class.fields[name] = field_type
            self._collect_type_refs(field_type)

    # ---------- Constructor ----------
    def enterConstructorDeclaration(self, ctx):
        if not self.current_class:
            return
        name = ctx.IDENTIFIER().getText()
        self.current_method = Method(name)
        self.current_class.methods[name] = self.current_method

    def exitConstructorDeclaration(self, ctx):
        self.current_method = None

    # ---------- Method ----------
    def enterMethodDeclaration(self, ctx):
        if not self.current_class:
            return
        name = ctx.IDENTIFIER().getText()
        self.current_method = Method(name)
        self.current_class.methods[name] = self.current_method

        # Parameters
        params = ctx.formalParameters().formalParameterList()
        if params:
            for p in params.formalParameter():
                p_type = p.typeType().getText()
                p_name = p.variableDeclaratorId().IDENTIFIER().getText()
                self.current_method.parameters[p_name] = p_type
                self._collect_type_refs(p_type)

        # Return type
        if ctx.typeTypeOrVoid():
            self.current_method.return_type = ctx.typeTypeOrVoid().getText()
            self._collect_type_refs(self.current_method.return_type)

    def exitMethodDeclaration(self, ctx):
        self.current_method = None

    # ---------- Local variable ----------
    def enterLocalVariableDeclaration(self, ctx):
        if not self.current_method:
            return
        var_type = ctx.typeType().getText()
        for v in ctx.variableDeclarators().variableDeclarator():
            name = v.variableDeclaratorId().IDENTIFIER().getText()
            self.current_method.local_vars[name] = var_type
            self._collect_type_refs(var_type)

            # Direct subtype creation
            if var_type in self.classes and self.classes[var_type].superclass == self.current_class.name:
                print(f" {self.current_class.name}.{self.current_method.name} creates local variable of subtype {var_type}")

    # ---------- Field access ----------
    def enterExpression1(self, ctx):
        if not self.current_method:
            return
        left = ctx.expression()
        right = ctx.IDENTIFIER() or ctx.methodCall()
        if not left or not right:
            return
        base = left.getText()
        if ctx.IDENTIFIER():
            self.current_method.field_accesses.append((base, ctx.IDENTIFIER().getText()))
        elif ctx.methodCall():
            self.current_method.method_calls.append((base, ctx.methodCall().IDENTIFIER().getText()))

    # ---------- Object creation ----------
    def enterCreator(self, ctx):
        if not self.current_method or not self.current_class:
            return
        created_type = ctx.createdName().getText()
        if created_type in self.classes and self.classes[created_type].superclass == self.current_class.name:
            print(f" {self.current_class.name}.{self.current_method.name} creates subtype instance {created_type}")
        self._collect_type_refs(created_type)

    # ---------- Static / Method calls ----------
    def enterExpression3(self, ctx):
        if not self.current_method:
            return
        mc = ctx.methodCall()
        if not mc:
            return
        # method name
        method_name = None
        if hasattr(mc, "IDENTIFIER") and mc.IDENTIFIER():
            if isinstance(mc.IDENTIFIER(), list):
                method_name = mc.IDENTIFIER()[-1].getText()
            else:
                method_name = mc.IDENTIFIER().getText()
        elif hasattr(mc, "methodName") and mc.methodName():
            method_name = mc.methodName().getText()
        if method_name:
            base = getattr(mc, "expression", lambda: None)()
            if base and base.getText() in self.classes:
                self.current_method.static_calls.append((base.getText(), method_name))
            else:
                self.current_method.method_calls.append((base.getText() if base else None, method_name))

    # ---------- Instanceof ----------
    def enterExpression2(self, ctx):
        if not self.current_method:
            return
        if hasattr(ctx, "typeType") and hasattr(ctx, "expression"):
            expr = ctx.expression()
            typ = ctx.typeType()
            if expr and typ:
                self.current_method.instanceof_checks = getattr(self.current_method, "instanceof_checks", [])
                self.current_method.instanceof_checks.append((expr.getText(), typ.getText()))
                self.current_class.type_references.add(typ.getText())

    # ---------- Helpers ----------
    def _collect_type_refs(self, text):
        if not self.current_class:
            return
        types = [text]
        match = self.GENERIC_RE.search(text)
        if match:
            types.extend([t.strip() for t in match.group(1).split(",")])
        for t in types:
            self.current_class.type_references.add(t)

# ======================================================
# Smell Detector
# ======================================================

class SubtypeSmellDetector:
    def __init__(self, classes):
        self.classes = classes
        self.subclasses = self._build_subclasses()
        self.dep_graph = self._build_dependency_graph()

    # Build subclass map
    def _build_subclasses(self):
        subs = {}
        for cls in self.classes.values():
            if cls.superclass:
                subs.setdefault(cls.superclass, set()).add(cls.name)
        return subs

    # Build class dependency graph (direct references)
    def _build_dependency_graph(self):
        graph = {}
        for cls in self.classes.values():
            deps = set()
            # Fields, locals, return types
            deps.update(cls.fields.values())
            for m in cls.methods.values():
                deps.update(m.parameters.values())
                deps.update(m.local_vars.values())
                deps.update([c for c, _ in m.static_calls if c])
                deps.update([c for c, _ in m.method_calls if c])
                deps.update(getattr(m, "instanceof_checks", []))
                if m.return_type:
                    deps.add(m.return_type)
            graph[cls.name] = set([t for t in deps if t in self.classes])
        return graph

    # DFS to detect any path supertype → subtype
    def _has_path_to_subtype(self, current, target, visited=None):
        if visited is None:
            visited = set()
        if current == target:
            return True
        if current in visited:
            return False
        visited.add(current)

        # Skip types not in self.classes
        if current not in self.classes:
            return False

        cls = self.classes[current]

        neighbors = set(cls.fields.values())
        for m in cls.methods.values():
            neighbors.update(m.parameters.values())
            neighbors.update(m.local_vars.values())
            if m.return_type:
                neighbors.add(m.return_type)
            for c, _ in m.static_calls + m.method_calls:
                if c:
                    neighbors.add(c)
            for _, t in getattr(m, "instanceof_checks", []):
                neighbors.add(t)
        # Only consider neighbors that exist in self.classes
        neighbors = [n for n in neighbors if n in self.classes]

        for n in neighbors:
            if self._has_path_to_subtype(n, target, visited):
                return True
        return False

    def detect(self):
        self._detect_direct_and_indirect_dependencies()

    def _detect_direct_and_indirect_dependencies(self):
        print("\n=== Direct & Indirect Supertype → Subtype Dependencies ===")
        found = False
        for supertype, subs in self.subclasses.items():
            for subtype in subs:
                direct = False
                # Safely get class info
                cls = self.classes.get(supertype)
                if not cls:
                    continue  # skip unknown types
                # Direct in fields
                if subtype in cls.fields.values():
                    direct = True
                # Direct in methods
                for m in cls.methods.values():
                    if subtype in m.parameters.values() or subtype in m.local_vars.values():
                        direct = True
                    if m.return_type == subtype:
                        direct = True
                    for c, _ in m.static_calls + m.method_calls:
                        if c == subtype:
                            direct = True
                    if getattr(m, "instanceof_checks", []):
                        if any(t == subtype for _, t in m.instanceof_checks):
                            direct = True

                if direct:
                    print(f" {supertype} directly depends on subtype {subtype}")
                    found = True
                else:
                    # Check indirect
                    if self._has_path_to_subtype(supertype, subtype):
                        print(f" {supertype} indirectly depends on subtype {subtype}")
                        found = True
        if not found:
            print(" No smells detected")

    def is_reference_unnecessary(self, supertype, subtype):
        """
        Returns True if the reference from `supertype` to `subtype` is unnecessary
        and safe to remove.
        """
        cls = self.classes.get(supertype)
        if not cls:
            return False  # unknown supertype

        # Check fields
        for field_type in cls.fields.values():
            if field_type == subtype:
                return False  # likely necessary

        # Check methods
        for m in cls.methods.values():
            # Parameters
            if subtype in m.parameters.values():
                return False
            # Return type
            if m.return_type == subtype:
                return False
            # Local vars
            if subtype in m.local_vars.values():
                # local var: candidate for removal
                continue
            # Method calls or static calls
            for c, _ in m.static_calls + m.method_calls:
                if c == subtype:
                    return False
            # Instanceof checks
            if hasattr(m, "instanceof_checks"):
                if any(t == subtype for _, t in m.instanceof_checks):
                    return False

        # If we reach here, the only references are local variables (or unused)
        return True


# ======================================================
# Runner
# ======================================================

def parse_java_file(path):
    input_stream = FileStream(path, encoding="utf-8", errors="ignore")
    lexer = JavaLexer(input_stream)
    stream = CommonTokenStream(lexer)
    parser = JavaParserLabeled(stream)
    tree = parser.compilationUnit()

    listener = SymbolTableListener()
    walker = ParseTreeWalker()
    walker.walk(listener, tree)

    return listener.classes

def parse_directory(dir_path):
    classes = {}
    for root, _, files in os.walk(dir_path):
        for f in files:
            if f.endswith(".java"):
                classes.update(parse_java_file(os.path.join(root, f)))
    return classes

if __name__ == "__main__":
    SRC = "F:/my-refactoring/jfreechart"
    classes = parse_directory(SRC)
    detector = SubtypeSmellDetector(classes)
    detector.detect()
    for supertype, subs in detector.subclasses.items():
        for subtype in subs:
            if detector.is_reference_unnecessary(supertype, subtype):
                print(f" Safe to remove {supertype} → {subtype} reference")
            else:
                print(f" Cannot safely remove {supertype} → {subtype}")
