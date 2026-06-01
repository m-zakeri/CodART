import os
import re
from collections import defaultdict
from antlr4 import *
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener

# -------------------------
# Class representation
# -------------------------

class ClassInfo:
    def __init__(self, name):
        self.name = name
        self.superclass = None
        self.fields = {}              # field_name -> type
        self.methods = set()
        self.type_references = set()  # for smell 2
        self.method_calls = set()     # (type_of_object, method_name)
        self.field_accesses = set()   # (type_of_object, field_name)
        self.local_vars = {}          # var_name -> type

# -------------------------
# Listener
# -------------------------

class SupertypeDependsOnSubtypeListener(JavaParserLabeledListener):
    def __init__(self):
        self.classes = {}
        self.current_class = None
        self.current_method_vars = {}  # symbol table for current method

    def enterClassDeclaration(self, ctx):
        class_name = ctx.IDENTIFIER().getText()
        self.current_class = ClassInfo(class_name)
        self.classes[class_name] = self.current_class
        if ctx.EXTENDS():
            self.current_class.superclass = ctx.typeType().getText()

    def exitClassDeclaration(self, ctx):
        self.current_class = None

    def enterFieldDeclaration(self, ctx):
        if not self.current_class:
            return
        field_type = ctx.typeType().getText()
        for var in ctx.variableDeclarators().variableDeclarator():
            field_name = var.variableDeclaratorId().getText()
            self.current_class.fields[field_name] = field_type
            self.current_class.type_references.add(field_type)

    def enterMethodDeclaration(self, ctx):
        if not self.current_class:
            return
        method_name = ctx.IDENTIFIER().getText()
        self.current_class.methods.add(method_name)
        self.current_method_vars = {}  # reset symbol table for method

    def exitMethodDeclaration(self, ctx):
        self.current_method_vars = {}

    def enterFormalParameter(self, ctx):
        if not self.current_class:
            return
        var_name = ctx.variableDeclaratorId().getText()
        var_type = ctx.typeType().getText()
        self.current_method_vars[var_name] = var_type
        self.current_class.type_references.add(var_type)

    def enterLocalVariableDeclaration(self, ctx):
        if not self.current_class:
            return
        var_type = ctx.typeType().getText()
        for decl in ctx.variableDeclarators().variableDeclarator():
            var_name = decl.variableDeclaratorId().getText()
            self.current_method_vars[var_name] = var_type
            self.current_class.type_references.add(var_type)

    def enterExpression(self, ctx):
        if not self.current_class:
            return

        # Detect field access: obj.field
        if ctx.getChildCount() == 3 and ctx.getChild(1).getText() == '.':
            obj = ctx.getChild(0).getText()
            member = ctx.getChild(2).getText()
            obj_type = self.current_method_vars.get(obj)
            if obj_type:
                self.current_class.field_accesses.add((obj_type, member))
                self.current_class.method_calls.add((obj_type, member))  # in case it's method

        # Detect instanceof
        if hasattr(ctx, "bop") and ctx.bop and ctx.bop.text == "instanceof":
            t = ctx.typeType().getText()
            self.current_class.type_references.add(t)

# -------------------------
# Helpers
# -------------------------

def build_subtype_map(classes):
    subtypes = defaultdict(set)
    for cls in classes.values():
        if cls.superclass:
            subtypes[cls.superclass].add(cls.name)
    return subtypes

def detect_supertype_field_depends_on_subtype(classes):
    subtypes = build_subtype_map(classes)
    smells = []
    for cls_name, cls in classes.items():
        for field_name, field_type in cls.fields.items():
            if field_type in subtypes.get(cls_name, set()):
                smells.append({"supertype": cls_name, "subtype": field_type})
    return smells

def detect_supertype_refers_to_subtype_name(classes):
    subtypes = build_subtype_map(classes)
    smells = []
    for cls_name, cls in classes.items():
        for t in cls.type_references:
            if t in subtypes.get(cls_name, set()):
                smells.append({"supertype": cls_name, "subtype": t})
    return smells

def detect_supertype_uses_subtype_members(classes):
    subtypes = build_subtype_map(classes)
    smells = []
    for super_name, super_cls in classes.items():
        for sub_name in subtypes.get(super_name, set()):
            sub_cls = classes.get(sub_name)
            if not sub_cls:
                continue
            # method calls
            for t, m in super_cls.method_calls:
                if t == sub_name and m in sub_cls.methods:
                    smells.append({"supertype": super_name, "subtype": sub_name, "member": m, "kind": "method"})
            # field accesses
            for t, f in super_cls.field_accesses:
                if t == sub_name and f in sub_cls.fields:
                    smells.append({"supertype": super_name, "subtype": sub_name, "member": f, "kind": "field"})
    return smells

def extract_type_names(type_text):
    return set(re.findall(r"[A-Z][A-Za-z0-9_]*", type_text))

# -------------------------
# File processing
# -------------------------

def analyze_java_file(java_file, all_classes):
    input_stream = FileStream(java_file, encoding="utf-8")
    lexer = JavaLexer(input_stream)
    stream = CommonTokenStream(lexer)
    parser = JavaParserLabeled(stream)
    tree = parser.compilationUnit()
    listener = SupertypeDependsOnSubtypeListener()
    walker = ParseTreeWalker()
    walker.walk(listener, tree)
    all_classes.update(listener.classes)

# -------------------------
# Main
# -------------------------

def main(path):
    all_classes = {}
    if os.path.isfile(path) and path.endswith(".java"):
        analyze_java_file(path, all_classes)
    elif os.path.isdir(path):
        for root, _, files in os.walk(path):
            for file in files:
                if file.endswith(".java"):
                    analyze_java_file(os.path.join(root, file), all_classes)
    else:
        print("❌ Invalid path")
        return

    # Smell 1
    smells1 = detect_supertype_field_depends_on_subtype(all_classes)
    print("\n=== Supertype Depends on Subtype (Field) ===")
    if not smells1:
        print("✅ No smells detected")
    else:
        for s in smells1:
            print(f"❌ {s['supertype']} contains field of subtype {s['subtype']}")

    # Smell 2
    smells2 = detect_supertype_refers_to_subtype_name(all_classes)
    print("\n=== Supertype Refers to Subtype Type Name ===")
    if not smells2:
        print("✅ No smells detected")
    else:
        for s in smells2:
            print(f"❌ {s['supertype']} refers to subtype type name {s['subtype']}")

    # Smell 3
    smells3 = detect_supertype_uses_subtype_members(all_classes)
    print("\n=== Supertype Uses Subtype Members ===")
    if not smells3:
        print("✅ No smells detected")
    else:
        for s in smells3:
            if s["kind"] == "method":
                print(f"❌ {s['supertype']} calls method '{s['member']}' defined in subtype {s['subtype']}")
            else:
                print(f"❌ {s['supertype']} accesses field '{s['member']}' defined in subtype {s['subtype']}")

# -------------------------
# Entry point
# -------------------------

if __name__ == "__main__":
    main("C:/Users/98910/Desktop/CyclicHierarchyExample/src")
