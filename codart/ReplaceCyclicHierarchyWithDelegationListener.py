from antlr4 import *
from antlr4.TokenStreamRewriter import TokenStreamRewriter
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener
from codart.gen.JavaLexer import JavaLexer
import os
import re

# ======================================================
# Symbol table models with line numbers
# ======================================================

class Method:
    def __init__(self, name, ctx=None):
        self.name = name
        self.parameters = {}       # var -> (type, line)
        self.local_vars = {}       # var -> (type, line)
        self.method_calls = []     # (base, method, line)
        self.field_accesses = []   # (base, field, line)
        self.return_type = None    # (type, line)
        self.static_calls = []     # (class_name, method, line)
        self.instanceof_checks = [] # (expr, type, line)
        self.ctx = ctx             # parse tree context (for rewriter)

class ClassInfo:
    def __init__(self, name, ctx=None):
        self.name = name
        self.superclass = None
        self.fields = {}           # field -> (type, line)
        self.methods = {}
        self.type_references = set()  # types referenced directly
        self.tokens = None         # TokenStream (for rewriting)
        self.rewriter = None       # TokenStreamRewriter
        self.ctx = ctx             # parse tree context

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
        self.current_class = ClassInfo(name, ctx)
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
        self.current_method = Method(name, ctx)
        self.current_class.methods[name] = self.current_method

    def exitConstructorDeclaration(self, ctx):
        self.current_method = None

    # ---------- Method ----------
    def enterMethodDeclaration(self, ctx):
        if not self.current_class:
            return
        name = ctx.IDENTIFIER().getText()
        self.current_method = Method(name, ctx)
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
# Smell Detector
# ======================================================

class SubtypeSmellDetector:
    def __init__(self, classes):
        self.classes = classes
        self.subclasses = self._build_subclasses()

    def _build_subclasses(self):
        subs = {}
        for cls in self.classes.values():
            if cls.superclass:
                subs.setdefault(cls.superclass, set()).add(cls.name)
        return subs

    def detect(self):
        print("\n=== Detecting Cyclic Hierarchy Smells ===")
        for supertype, subs in self.subclasses.items():
            for subtype in subs:
                cls = self.classes.get(supertype)
                if not cls:
                    continue
                for m in cls.methods.values():
                    for expr, t, line in getattr(m, "instanceof_checks", []):
                        if t == subtype:
                            print(f" {supertype}.{m.name} uses instanceof {subtype} at line {line}")

    def find_unnecessary_references(self, supertype, subtype):
        cls = self.classes.get(supertype)
        if not cls:
            return []

        locations = []
        for m_name, m in cls.methods.items():
            for expr, t, line in getattr(m, "instanceof_checks", []):
                if t == subtype:
                    locations.append(("instanceof", m_name, line, m.ctx))
        return locations

# ======================================================
# Refactoring logic with TokenStreamRewriter
# ======================================================

class CyclicHierarchyRefactorer:
    def __init__(self, classes, detector: SubtypeSmellDetector):
        self.classes = classes
        self.detector = detector

    def refactor(self):
        for supertype, subs in self.detector.subclasses.items():
            for subtype in subs:
                locations = self.detector.find_unnecessary_references(supertype, subtype)
                if not locations:
                    continue
                print(f"\nRefactoring {supertype} → {subtype}")
                for kind, method_name, line, method_ctx in locations:
                    if kind == "instanceof":
                        self._extract_instanceof_to_subtype(supertype, subtype, method_name, method_ctx)

    def _extract_instanceof_to_subtype(self, supertype, subtype, method_name, method_ctx):
        cls_super = self.classes[supertype]
        cls_sub = self.classes[subtype]
        rewriter = cls_super.rewriter
        if not rewriter:
            print(f"  No rewriter available for {supertype}")
            return

        # Simplified: extract the entire method body (for demo purposes)
        start = method_ctx.methodBody().start.tokenIndex
        stop = method_ctx.methodBody().stop.tokenIndex
        method_body_text = rewriter.getText(start, stop)

        # Replace supertype method body with a polymorphic delegation
        delegation = f"return this.{method_name}For{subtype}();"
        rewriter.replaceRange(start, stop, delegation)
        print(f"  Supertype method {method_name} body replaced with polymorphic call to {subtype}")

        # Add new method to subtype
        new_method_name = f"{method_name}For{supertype}"
        new_method_code = f"public {method_ctx.typeTypeOrVoid().getText()} {new_method_name}() {method_body_text}"
        # Insert at the end of subtype class
        cls_sub.rewriter.insertAfterToken(cls_sub.ctx.stop, "\n" + new_method_code + "\n")
        print(f"  Added new method {new_method_name} in subtype {subtype}")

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

    # Add rewriter to each class
    for cls in listener.classes.values():
        cls.tokens = stream
        cls.rewriter = TokenStreamRewriter(stream)
    return listener.classes

def parse_directory(dir_path):
    classes = {}
    for root, _, files in os.walk(dir_path):
        for f in files:
            if f.endswith(".java"):
                classes.update(parse_java_file(os.path.join(root, f)))
    return classes

if __name__ == "__main__":
    SRC = "C:/Users/98910/Desktop/CyclicHierarchyExample/src"
    classes = parse_directory(SRC)
    detector = SubtypeSmellDetector(classes)
    detector.detect()

    refactorer = CyclicHierarchyRefactorer(classes, detector)
    refactorer.refactor()

    # Save rewritten Java files
    for cls in classes.values():
        if cls.rewriter:
            java_file_path = os.path.join(SRC, f"{cls.name}.java")
            with open(java_file_path, "w", encoding="utf-8") as f:
                f.write(cls.rewriter.getDefaultText())
            print(f" Rewritten file saved: {java_file_path}")
