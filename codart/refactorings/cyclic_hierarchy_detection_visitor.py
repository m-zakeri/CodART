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
        self.type_references = set()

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
        if self.current_class is None:
            # Ignore fields outside classes
            return
        field_type = ctx.typeType().getText()
        for var in ctx.variableDeclarators().variableDeclarator():
            name = var.variableDeclaratorId().IDENTIFIER().getText()
            self.current_class.fields[name] = field_type
            self._collect_type_refs(field_type)

    # ---------- Constructor ----------
    # def enterConstructorDeclaration(self, ctx):
    #     if self.current_class is None:
    #         return
    #     name = self.current_class.name  # constructor name is class name
    #     self.current_method = Method(name)  # treat constructor like a method
    #     self.current_class.methods[name] = self.current_method
    def enterConstructorDeclaration(self, ctx):
        if self.current_class is None:
            return
        name = ctx.IDENTIFIER().getText()  # or just self.current_class.name
        self.current_method = Method(name)
        self.current_class.methods[name] = self.current_method

    def exitConstructorDeclaration(self, ctx):
        self.current_method = None

    # ---------- Method ----------
    def enterMethodDeclaration(self, ctx):
        if self.current_class is None:
            # Ignore methods outside classes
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

            #  Detect local var of subtype
            if var_type in self.classes and self.classes[var_type].superclass == self.current_class.name:
                print(
                    f" {self.current_class.name}.{self.current_method.name} creates local variable of subtype {var_type}")

    # ---------- Method call ----------
    # def enterExpression3(self, ctx):
    #     if not self.current_method:
    #         return
    #     mc = ctx.methodCall()
    #     if mc:
    #         if mc.IDENTIFIER():
    #             self.current_method.method_calls.append((None, mc.IDENTIFIER().getText()))
    #         elif mc.expression() and mc.IDENTIFIER():
    #             base = mc.expression().getText()
    #             self.current_method.method_calls.append((base, mc.IDENTIFIER().getText()))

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
    # def enterCreator(self, ctx):
    #     if not self.current_method:
    #         return
    #     type_name = ctx.createdName().getText()
    #     self._collect_type_refs(type_name)

    def enterCreator(self, ctx):
        # ctx.typeType() gives the type being created
        if self.current_method is None or self.current_class is None:
            return
        created_type = ctx.createdName().getText()
        if created_type in self.classes and self.classes[created_type].superclass == self.current_class.name:
            print(f" {self.current_class.name}.{self.current_method.name} creates subtype instance {created_type}")

    # ---------- Instanceof ----------
    def enterExpression2(self, ctx):
        """
        Detect 'instanceof' checks: if (x instanceof Dog) { ... }
        """
        if not self.current_method:
            return

        # ctx is Expression2Context, which may have 'typeType()' and 'expression()'
        if hasattr(ctx, "typeType") and hasattr(ctx, "expression"):
            expr = ctx.expression()
            typ = ctx.typeType()
            if expr and typ:
                var_name = expr.getText()
                type_name = typ.getText()
                self.current_method.instanceof_checks.append((var_name, type_name))
                self.current_class.type_references.add(type_name)

    # ---------- Static method call ----------
    def enterExpression3(self, ctx):
        if not self.current_method:
            return

        mc = ctx.methodCall()
        if not mc:
            return

        # method_name = mc.IDENTIFIER().getText() if mc.IDENTIFIER() else None
        # method call inside expression
        if mc is None or self.current_method is None:
            return

        # get method name safely
        method_name = None
        if hasattr(mc, "IDENTIFIER") and mc.IDENTIFIER():
            # some versions generate a list
            if isinstance(mc.IDENTIFIER(), list):
                method_name = mc.IDENTIFIER()[-1].getText()
            else:
                method_name = mc.IDENTIFIER().getText()
        elif hasattr(mc, "methodName") and mc.methodName():
            method_name = mc.methodName().getText()

        if method_name:
            # detect static call: no base expression
            self.current_method.method_calls.append((None, method_name))

        # Some contexts have 'expression()', some don't (static calls)
        base = getattr(mc, "expression", lambda: None)()
        if base and method_name:
            # It's either a static call (base is class) or instance call
            if base.getText() in self.classes:
                self.current_method.static_calls.append((base.getText(), method_name))
            else:
                self.current_method.method_calls.append((base.getText(), method_name))
        elif method_name:
            # simple call without base
            self.current_method.method_calls.append((None, method_name))

    # ---------- Helpers ----------
    def _collect_type_refs(self, text):
        if not self.current_class:
            return
        types = [text]
        # parse generics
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
        self._detect_field_and_type_smell()
        self._detect_member_usage_smell()
        self._detect_return_and_creation_smell()
        self._detect_static_and_instanceof()

    # ---------- Field / Parameter / Local ----------
    def _detect_field_and_type_smell(self):
        print("\n=== Supertype Depends on Subtype (Field / Param / Local) ===")
        found = False
        for cls in self.classes.values():
            if cls.name not in self.subclasses:
                continue
            subtypes = self.subclasses[cls.name]
            # fields
            for ftype in cls.fields.values():
                if ftype in subtypes:
                    print(f" {cls.name} has field of subtype {ftype}")
                    found = True
            # method parameters & locals
            for m in cls.methods.values():
                for t in m.parameters.values():
                    if t in subtypes:
                        print(f" {cls.name}.{m.name} uses subtype type {t}")
                        found = True
                for t in m.local_vars.values():
                    if t in subtypes:
                        print(f" {cls.name}.{m.name} declares local subtype {t}")
                        found = True
        if not found:
            print(" No smells detected")

    # ---------- Member usage ----------
    def _detect_member_usage_smell(self):
        print("\n=== Supertype Uses Subtype Members ===")
        found = False
        for cls in self.classes.values():
            if cls.name not in self.subclasses:
                continue
            subtypes = self.subclasses[cls.name]
            for m in cls.methods.values():
                for base, method in m.method_calls:
                    # check param base
                    if base in m.parameters and m.parameters[base] in subtypes:
                        print(f" {cls.name}.{m.name} calls method {method}() of subtype {m.parameters[base]}")
                        found = True
                for base, field in m.field_accesses:
                    if base in m.parameters and m.parameters[base] in subtypes:
                        print(f" {cls.name}.{m.name} accesses field {field} of subtype {m.parameters[base]}")
                        found = True
        if not found:
            print(" No smells detected")

    # ---------- Return type / Object creation / Generics ----------
    def _detect_return_and_creation_smell(self):
        print("\n=== Supertype Depends on Subtype (Return / Creation / Generics) ===")
        found = False
        for cls in self.classes.values():
            if cls.name not in self.subclasses:
                continue
            subtypes = self.subclasses[cls.name]
            for m in cls.methods.values():
                # return type
                if m.return_type in subtypes:
                    print(f" {cls.name}.{m.name} returns subtype {m.return_type}")
                    found = True
                # local vars (object creation & generics)
                for var_type in list(m.local_vars.values()) + list(cls.fields.values()):
                    # remove generics wrapper
                    clean_type = re.sub(r'<.*?>', '', var_type)
                    if clean_type in subtypes:
                        print(f" {cls.name}.{m.name} uses subtype {clean_type} in creation/generics")
                        found = True
        if not found:
            print(" No smells detected")

    # ---------- Static calls / instanceof ----------
    def _detect_static_and_instanceof(self):
        print("\n=== Supertype Uses Subtype (Static / instanceof) ===")
        found = False
        for cls in self.classes.values():
            if cls.name not in self.subclasses:
                continue
            subtypes = self.subclasses[cls.name]
            for m in cls.methods.values():
                # static calls
                for c, method in m.static_calls:
                    if c in subtypes:
                        print(f" {cls.name}.{m.name} calls static method {method}() of subtype {c}")
                        found = True
                # instanceof
                for t in cls.type_references:
                    if t in subtypes:
                        print(f" {cls.name}.{m.name} uses subtype {t} in instanceof/generics")
                        found = True
        if not found:
            print(" No smells detected")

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
    SRC = "F:/my-refactoring/ant"
    classes = parse_directory(SRC)
    detector = SubtypeSmellDetector(classes)
    detector.detect()
