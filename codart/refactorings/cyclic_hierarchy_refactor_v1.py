from antlr4 import *
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener
from codart.gen.JavaLexer import JavaLexer
import os
import re

# ======================================================
# Symbol table models with line numbers
# ======================================================

class Method:
    def __init__(self, name):
        self.name = name
        self.parameters = {}       # var -> (type, line)
        self.local_vars = {}       # var -> (type, line)
        self.method_calls = []     # (base, method, line)
        self.field_accesses = []   # (base, field, line)
        self.return_type = None    # (type, line)
        self.static_calls = []     # (class_name, method, line)
        self.instanceof_checks = [] # (expr, type, line)

class ClassInfo:
    def __init__(self, name):
        self.name = name
        self.superclass = None
        self.fields = {}           # field -> (type, line)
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
        line = ctx.start.line
        for var in ctx.variableDeclarators().variableDeclarator():
            name = var.variableDeclaratorId().IDENTIFIER().getText()
            self.current_class.fields[name] = (field_type, line)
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
                line = p.start.line
                self.current_method.parameters[p_name] = (p_type, line)
                self._collect_type_refs(p_type)

        # Return type
        if ctx.typeTypeOrVoid():
            t = ctx.typeTypeOrVoid().getText()
            line = ctx.typeTypeOrVoid().start.line
            self.current_method.return_type = (t, line)
            self._collect_type_refs(t)

    def exitMethodDeclaration(self, ctx):
        self.current_method = None

    # ---------- Local variable ----------
    def enterLocalVariableDeclaration(self, ctx):
        if not self.current_method:
            return
        var_type = ctx.typeType().getText()
        line = ctx.start.line
        for v in ctx.variableDeclarators().variableDeclarator():
            name = v.variableDeclaratorId().IDENTIFIER().getText()
            self.current_method.local_vars[name] = (var_type, line)
            self._collect_type_refs(var_type)

            # Direct subtype creation
            if var_type in self.classes and self.classes[var_type].superclass == self.current_class.name:
                print(f"❌ {self.current_class.name}.{self.current_method.name} creates local variable of subtype {var_type} at line {line}")

    # ---------- Field access ----------
    def enterExpression1(self, ctx):
        if not self.current_method:
            return
        left = ctx.expression()
        right = ctx.IDENTIFIER() or ctx.methodCall()
        if not left or not right:
            return
        base = left.getText()
        line = ctx.start.line
        if ctx.IDENTIFIER():
            self.current_method.field_accesses.append((base, ctx.IDENTIFIER().getText(), line))
        elif ctx.methodCall():
            self.current_method.method_calls.append((base, ctx.methodCall().IDENTIFIER().getText(), line))

    # ---------- Object creation ----------
    def enterCreator(self, ctx):
        if not self.current_method or not self.current_class:
            return
        created_type = ctx.createdName().getText()
        line = ctx.start.line
        if created_type in self.classes and self.classes[created_type].superclass == self.current_class.name:
            print(f"❌ {self.current_class.name}.{self.current_method.name} creates subtype instance {created_type} at line {line}")
        self._collect_type_refs(created_type)

    # ---------- Static / Method calls ----------
    def enterExpression3(self, ctx):
        if not self.current_method:
            return
        mc = ctx.methodCall()
        if not mc:
            return
        line = ctx.start.line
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
                self.current_method.static_calls.append((base.getText(), method_name, line))
            else:
                self.current_method.method_calls.append((base.getText() if base else None, method_name, line))

    # ---------- Instanceof ----------
    def enterExpression2(self, ctx):
        if not self.current_method:
            return
        if hasattr(ctx, "typeType") and hasattr(ctx, "expression"):
            expr = ctx.expression()
            typ = ctx.typeType()
            line = ctx.start.line
            if expr and typ:
                self.current_method.instanceof_checks.append((expr.getText(), typ.getText(), line))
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
# Smell Detector with line tracking
# ======================================================

class SubtypeSmellDetector:
    def __init__(self, classes):
        self.classes = classes
        self.subclasses = self._build_subclasses()
        self.dep_graph = self._build_dependency_graph()

    def _build_subclasses(self):
        subs = {}
        for cls in self.classes.values():
            if cls.superclass:
                subs.setdefault(cls.superclass, set()).add(cls.name)
        return subs

    def _build_dependency_graph(self):
        graph = {}
        for cls in self.classes.values():
            deps = set()
            deps.update([t for t, _ in cls.fields.values()])
            for m in cls.methods.values():
                deps.update([t for t, _ in m.parameters.values()])
                deps.update([t for t, _ in m.local_vars.values()])
                deps.update([c for c, _, _ in m.static_calls if c])
                deps.update([c for c, _, _ in m.method_calls if c])
                deps.update([t for _, t, _ in m.instanceof_checks])
                if m.return_type:
                    deps.add(m.return_type[0])
            graph[cls.name] = set([t for t in deps if t in self.classes])
        return graph

    def _has_path_to_subtype(self, current, target, visited=None):
        if visited is None:
            visited = set()
        if current == target:
            return True
        if current in visited:
            return False
        visited.add(current)

        if current not in self.classes:
            return False

        cls = self.classes[current]
        neighbors = set([t for t, _ in cls.fields.values()])
        for m in cls.methods.values():
            neighbors.update([t for t, _ in m.parameters.values()])
            neighbors.update([t for t, _ in m.local_vars.values()])
            if m.return_type:
                neighbors.add(m.return_type[0])
            for c, _, _ in m.static_calls + m.method_calls:
                if c:
                    neighbors.add(c)
            for _, t, _ in getattr(m, "instanceof_checks", []):
                neighbors.add(t)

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
                cls = self.classes.get(supertype)
                if not cls:
                    continue
                if any(t == subtype for t, _ in cls.fields.values()):
                    direct = True
                for m in cls.methods.values():
                    if any(t == subtype for t, _ in m.parameters.values()):
                        direct = True
                    if any(t == subtype for t, _ in m.local_vars.values()):
                        direct = True
                    if m.return_type and m.return_type[0] == subtype:
                        direct = True
                    for c, _, _ in m.static_calls + m.method_calls:
                        if c == subtype:
                            direct = True
                    if any(t == subtype for _, t, _ in getattr(m, "instanceof_checks", [])):
                        direct = True
                if direct:
                    print(f"❌ {supertype} directly depends on subtype {subtype}")
                    found = True
                else:
                    if self._has_path_to_subtype(supertype, subtype):
                        print(f"❌ {supertype} indirectly depends on subtype {subtype}")
                        found = True
        if not found:
            print("✅ No smells detected")

    def find_unnecessary_references(self, supertype, subtype):
        """
        Returns a list of (kind, method_or_field_name, line) for references that are unnecessary.
        """
        cls = self.classes.get(supertype)
        if not cls:
            return []

        locations = []

        for m_name, m in cls.methods.items():
            # Local variables
            for var_name, (t, line) in m.local_vars.items():
                if t == subtype:
                    locations.append(("local_variable", m_name, line))
            # Parameters
            for param_name, (t, line) in m.parameters.items():
                if t == subtype:
                    locations.append(("parameter", m_name, line))
            # Return type
            if m.return_type and m.return_type[0] == subtype:
                locations.append(("return_type", m_name, m.return_type[1]))

        # Fields
        for field_name, (t, line) in cls.fields.items():
            if t == subtype:
                locations.append(("field", field_name, line))

        return locations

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
            locations = detector.find_unnecessary_references(supertype, subtype)
            if locations:
                for kind, method_or_field, line in locations:
                    print(f"✅ Unnecessary {kind} reference to {subtype} in {method_or_field} at line {line}")
            else:
                print(f"⚠️ Cannot safely remove {supertype} → {subtype}")
