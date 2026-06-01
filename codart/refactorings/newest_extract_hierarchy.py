import os
import sys
import argparse
from time import time
from antlr4 import *
from antlr4.TokenStreamRewriter import TokenStreamRewriter
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener
from collections import defaultdict
import re


class SymbolTableListener(JavaParserLabeledListener):
    def __init__(self):
        self.abstract_classes = set()
        self.subclasses = {}  # {superclass: [subclasses]}
        self.abstract_methods = []  # {class: [abstract method names]}
        self.static_constants = {}  # {class: [static constant names]}
        self.current_is_abstract = False
        self.current_class = None
        self.superclass_name = None
        self.methods = {}
        self.current_abstract = None
        self.class_modifiers = []
        self.class_name = None

    def enterClassOrInterfaceModifier(self, ctx:JavaParserLabeled.ClassOrInterfaceModifierContext):
        self.class_modifiers = ctx.getText()

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.class_name = ctx.IDENTIFIER().getText()

        # Track superclass relationships
        if ctx.IMPLEMENTS():
            superclass = ctx.typeList().getText()
            self.abstract_classes.add(superclass)
            self.subclasses.setdefault(superclass, []).append(self.class_name)

        if ctx.EXTENDS():
            superclass = ctx.typeType().getText()
            self.abstract_classes.add(superclass)
            self.subclasses.setdefault(superclass, []).append(self.class_name)

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        modifiers = [m.getText() for m in ctx.parentCtx.modifier()]
        if "static" in modifiers and "final" in modifiers:
            if self.current_class:
                var_name = ctx.variableDeclarators().variableDeclarator(0).variableDeclaratorId().getText()
                self.static_constants[self.current_class].append(var_name)

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        abstract_method = ctx.IDENTIFIER().getText()
        method_body = ctx.methodBody()
        # Check if method has NO body (i.e., abstract methods)
        if method_body is None or method_body.getText() == ";":
            self.abstract_methods.append(abstract_method)
            print(f"📄 Found abstract method '{self.abstract_methods}' in abstract class '{self.abstract_classes}'")

        if self.current_is_abstract:
            modifiers = [m.getText() for m in ctx.parentCtx.modifier()]
            if "abstract" in modifiers:
                method_name = ctx.IDENTIFIER().getText()
                self.abstract_methods[self.current_class].append(method_name)


class ConditionalStatementsListener(JavaParserLabeledListener):
    def __init__(self, abstract_classes, subclasses, abstract_methods):
        self.abstract_classes = abstract_classes
        self.subclasses = subclasses
        self.abstract_methods = abstract_methods
        self.operators = ["==", "!=", "<=", ">=", "instanceof"]
        self.detected_smells = []
        self.parameters = []

        self.visited_methods = set()
        self.enter_class = False
        self.enter_method = False
        self.if_else = False
        self.switch = False
        self.class_identifier = ""
        self.method_identifier = ""
        self.if_conditions = []
        self.switch_condition = []
        self.fields = []
        self.literals = []
        self.switch_label = []
        self.else_count = 0
        self.class_fields = set()
        self.getters = {}  # key = methodName, value = fieldName
        self.static_fields = []
        self.enum_constants = []
        self.rtti_smells = []

        # self.abstract_classes = []
        self.abstract_getters = defaultdict(list)
        self.abstract_var_to_type = {}
        self.current_abstract = None
        self.class_modifiers = []
        self.method_called = []
        self.abstract_method = []

    def enterClassOrInterfaceModifier(self, ctx:JavaParserLabeled.ClassOrInterfaceModifierContext):
        self.class_modifiers = ctx.getText()


    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.enter_class = True
        self.class_identifier = ctx.IDENTIFIER().getText()
        class_name = ctx.IDENTIFIER().getText()
        # if "abstract" in self.class_modifiers:
        #     self.abstract_classes.append(class_name)
        #     self.current_abstract = class_name
        # else:
        #     self.current_abstract = None


    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        # field = ctx.variableDeclarators().variableDeclaratorId().var.getText()
        # self.fields.append(field)
        # Save class field names
        for declarator in ctx.variableDeclarators().variableDeclarator():
            field_name = declarator.variableDeclaratorId().getText()
            self.class_fields.add(field_name)
            print(",,,", self.class_fields)
        parent = ctx.parentCtx  # should be memberDeclaration
        grandparent = parent.parentCtx if parent else None

        if grandparent and hasattr(grandparent, 'modifier'):
            modifiers = grandparent.modifier()
            is_static = any(m.getText() == 'static' for m in modifiers)

            if is_static:
                var_type = ctx.typeType().getText()
                var_names = [v.variableDeclaratorId().getText() for v in ctx.variableDeclarators().variableDeclarator()]
                for name in var_names:
                    self.static_fields.append((var_type, name))
                    print("......", self.static_fields)

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        method_name = ctx.IDENTIFIER().getText()
        parameters = []

        # Check if method has parameters
        formal_params_ctx = ctx.formalParameters()
        if formal_params_ctx:
            param_list_ctx = formal_params_ctx.formalParameterList()
            if param_list_ctx:
                for param in param_list_ctx.formalParameter():
                    # Extract parameter type
                    if param.typeType():
                        param_type = param.typeType().getText()
                        for superClass in self.abstract_classes:
                            if superClass == param_type:
                                # Extract parameter name
                                param_name = param.variableDeclaratorId().getText()
                                parameters.append((param_type, param_name))
                                self.parameters.append(param_name)
                                print("ggg", self.parameters)
                    else:
                        param_type = "Unknown"


        self.enter_method = True
        self.method_identifier = ctx.IDENTIFIER().getText()
        parameters = ctx.formalParameters().getText()
        return_type = ctx.typeTypeOrVoid().getText()

        self.abstract_method = ctx.IDENTIFIER().getText()
        method_body = ctx.methodBody()

        # Check if method has NO body (i.e., abstract methods)
        if method_body is None or method_body.getText() == ";":
            if self.current_abstract:
                self.abstract_getters[self.current_abstract].append(self.abstract_method)
                print(f"📄 Found abstract method '{self.abstract_method}' in abstract class '{self.current_abstract}'")

        if parameters != "()" or return_type == "void":
            return

        if self.method_identifier.startswith("get") or self.method_identifier.startswith("is"):
            method_body = ctx.methodBody().getText()

            for field in self.class_fields:
                if f"return{field}" in method_body or f"return this.{field}" in method_body:
                    self.getters[self.method_identifier] = field


    def enterEnumDeclaration(self, ctx: JavaParserLabeled.EnumDeclarationContext):
        if ctx.enumConstants():
            for enum_constant in ctx.enumConstants().enumConstant():
                name = enum_constant.IDENTIFIER().getText()
                self.enum_constants.append(name)
                print("!!!", self.enum_constants)

    def enterEnhancedForControl(self, ctx: JavaParserLabeled.EnhancedForControlContext):
        var_type = ctx.typeType().getText()
        # self.abstract_var_to_type[var_name] = var_type
        # print("....i", self.abstract_var_to_type[var_name])
        for superClass in self.abstract_classes:
            if superClass == var_type:
                # Extract parameter name
                var_name = ctx.variableDeclaratorId().getText()
                self.parameters.append(var_name)
                print("ggg2", self.parameters)


    def enterMethodCall0(self, ctx:JavaParserLabeled.MethodCall0Context):
        called_method = ctx.getText()
        print("mmmmm", self.abstract_method)
        if called_method in self.abstract_method:
            print("mmmmm", called_method)


    def enterFormalParameter(self, ctx: JavaParserLabeled.FormalParameterContext):
        parameter = ctx.variableDeclaratorId().getText()
        self.fields.append(parameter)

    def enterVariableDeclarator(self, ctx: JavaParserLabeled.VariableDeclaratorContext):
        variable = ctx.variableDeclaratorId().getText()
        if ctx.variableInitializer():
            self.literals.append(variable)
        else:
            self.fields.append(variable)

    def enterPrimary3(self, ctx: JavaParserLabeled.Primary3Context):
        exp = ctx.getText()
        self.literals.append(exp)

    # def enterMethodCall0(self, ctx: JavaParserLabeled.MethodCall0Context):
    #     getter = ctx.getText()
    #     # print("***", getter)
    #     self.fields.append(getter)

    # def enterExpression1(self, ctx: JavaParserLabeled.Expression1Context):
    #     getter = ctx.getText()
    #     # print("...", getter)
    #     self.fields.append(getter)

    def enterStatement2(self, ctx: JavaParserLabeled.Statement2Context):
        self.if_else = True
        if ctx.ELSE():
            self.else_count += 1
        condition = ctx.parExpression().expression().getText()  # Extract the condition
        self.if_conditions.append(condition)

        # Example: (shape instanceof Circle)
        if "instanceof" in condition:
            lhs, rhs = self.split_instanceof(condition)
            self.check_type_check(lhs, rhs, ctx.start.line)

        # Pattern 2: getClass() == SubClass.class
        elif re.search(r"\.getClass\(\)\s*==\s*\w+\.class", condition):
            lhs, rhs = self.split_getclass_equality(condition)
            self.check_type_check(lhs, rhs, ctx.start.line)

        # Pattern 3: getClass().equals(SubClass.class)
        elif re.search(r"\.getClass\(\)\.equals\(\s*\w+\.class\s*\)", condition):
            lhs, rhs = self.split_getclass_equals(condition)
            self.check_type_check(lhs, rhs, ctx.start.line)

        # Match pattern: var.getType() == CONSTANT
        elif re.search(r"(\w+)\.(\w+)\(\)\s*==\s*(\w+(\.\w+)?)", condition):
            lhs, rhs = self.split_condition(condition)
            self.check_encoded_type(lhs, rhs, ctx.start.line)
        # print("m", m)
        # if m:
        #     var, method, rhs_full = m.group(1), m.group(2), m.group(3)
        #     self.check_encoded_type(var, method, rhs_full, ctx.start.line)


    def exitStatement2(self, ctx: JavaParserLabeled.Statement2Context):
        if self.method_identifier in self.visited_methods:
            return  # Skip redundant calls
        self.visited_methods.add(self.method_identifier)
        self.if_else = False
        if self.else_count > 0:
            for condition in self.if_conditions:
                operators = ["==", "!=", "<=", ">="]
                if any(op in condition for op in operators):
                    lhs, rhs = self.split_condition(condition)
                    found = False  # Stop searching once a match is found
                    for field in self.fields:
                        for literal in self.literals:
                            print("field:" + field + "..." + "literal:" + literal)
                            match_direct = (lhs == field and rhs == literal) or (rhs == field and lhs == literal)
                            match_getter = (self.is_getter_invocation(lhs, self.getters) and rhs == literal) or \
                                           (self.is_getter_invocation(rhs, self.getters) and lhs == literal)

                            if match_direct or match_getter:
                                print("✔️ Found IF/ELSE condition using type field or its getter!")
                                print(f"→ Condition: {condition}")
                                print(f"→ LHS: {lhs}, RHS: {rhs}")
                                print(f"→ Field: {field}, Literal: {literal}")
                                found = True
                                break
                        if found:
                            break
                        #     if (field == lhs and literal == rhs) or (field == rhs and literal == lhs):
                        #         print("Found IF statement involving type field!", self.method_identifier)
                        #         print("condition is:", condition, "field is:", field, "literal is :", literal)
                        #         found = True
                        #         break
                        # if found:
                        #     break

        if self.method_identifier in self.visited_methods:
            return
        self.visited_methods.add(self.method_identifier)

        if self.else_count > 0:
            for condition in self.if_conditions:
                statement_text = ctx.getText()

                # 1️⃣ Check if it calls an abstract getter method like phone.getPhoneType()
                match = re.findall(r"(\w+)\.(\w+)\s*\(", condition)
                for var, method in match:
                    if var in self.abstract_var_to_type:
                        abstract_type = self.abstract_var_to_type[var]
                        if method in self.abstract_getters[abstract_type]:
                            print(f"🔥 RTTI via abstract method detected in {self.method_identifier}")
                            print(f"→ Variable: {var} (type {abstract_type})")
                            print(f"→ Abstract method: {method}()")
                            print(f"→ Condition: {condition}")

                            # 2️⃣ Detect enum/static type constants in comparison
                            if "==" in condition or "!=" in condition:
                                print(f"→ Comparing return of abstract method to a constant → {condition}")

                            # 3️⃣ Check for downcasting
                            cast_pattern = re.findall(r"\((\w+)\)\s*" + var, statement_text)
                            if cast_pattern:
                                print(f"→ Downcast detected: {cast_pattern}")

                            # 4️⃣ Check subclass method calls
                            subclass_calls = re.findall(rf"{var}\.(\w+)\(", statement_text)
                            if subclass_calls:
                                print(f"→ Subclass method invocations detected: {subclass_calls}")


        return self.method_identifier

    def enterStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        self.switch = True
        statement = ctx.SWITCH()
        if statement:
            condition = ctx.parExpression().expression().getText()
            self.switch_condition.append(condition)

    def enterSwitchLabel(self, ctx: JavaParserLabeled.SwitchLabelContext):
        label = ctx.getText()
        self.switch_label.append(label)

    def exitStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        for field in self.fields:
            for literal in self.literals:
                if field in self.switch_condition and f"case{literal}:" in self.switch_label:
                    self.switch = False
                    print("Found Switch statement involving type field!", self.method_identifier)
                    return self.method_identifier
                for getter in self.getters:
                    if f"{getter}()" in self.switch_condition and f"case{literal}:" in self.switch_label:
                        print("12", getter, self.switch_condition)
                        self.switch = False
                        print("Found Switch statement involving type field!", self.method_identifier)
                        return self.method_identifier

    def exitMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        self.enter_method = False

    def exitClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.enter_class = False

    def exitExpression1(self, ctx: JavaParserLabeled.Expression1Context):
        text = ctx.getText()
        if "." in text and text[0].isupper():  # crude but effective enum check
            self.literals.append(text)

    def split_condition(self, condition: str):
        """
        Split the condition into left-hand side (lhs) and right-hand side (rhs).
        """
        for op in ["==", "!=", "<=", ">="]:
            if op in condition:
                return condition.split(op)
        return "", ""

    def is_getter_invocation(self, expr: str, known_getters: set) -> bool:
        """
        Check if the expression looks like a getter invocation.
        Accepts forms like: phone.getType(), this.getType(), getType()
        """
        for getter in known_getters:
            if expr.endswith(f".{getter}()") or expr == f"{getter}()":
                return True
        return False


    def split_instanceof(self, condition):
        parts = condition.replace("(", "").replace(")", "").split("instanceof")
        lhs = parts[0].strip()
        rhs = parts[1].strip()
        return lhs, rhs

    def split_getclass_equality(self, condition):
        # Example: (s.getClass() == Circle.class)
        m = re.search(r"(\w+)\.getClass\(\)\s*==\s*(\w+)\.class", condition)
        if m:
            lhs = m.group(1)
            rhs = m.group(2)
            return lhs, rhs
        return None, None

    def split_getclass_equals(self, condition):
        # Example: s.getClass().equals(Circle.class)
        m = re.search(r"(\w+)\.getClass\(\)\.equals\(\s*(\w+)\.class\s*\)", condition)
        if m:
            lhs = m.group(1)
            rhs = m.group(2)
            return lhs, rhs
        return None, None


    def check_type_check(self, lhs, rhs, line):
        for superClass in self.abstract_classes:
            subclasses = self.subclasses.get(superClass, [])
            if rhs in subclasses and lhs in self.parameters:
                self.detected_smells.append({
                    "line": line,
                    "super": superClass,
                    "sub": rhs,
                    "variable": lhs
                })

    def check_encoded_type(self, lhs, rhs, line):
        if "." in lhs and "(" in lhs and lhs.endswith(")"):
            lhs_f = lhs.split(".")[0]  # 'type'
            lhs_l = lhs.split(".")[1].split("(")[0]  # 'getType'
            for superClass in self.abstract_classes:
                if lhs_f in self.parameters and lhs_l in self.abstract_methods:
                    print("uuuu")
                    self.detected_smells.append({
                        "line": line,
                        "super": superClass,
                        "sub": rhs,
                        "variable": lhs
                    })


def get_all_java_files(directory):
    java_files = []
    for root, _, files in os.walk(directory):
        for file in files:
            if file.endswith(".java"):
                java_files.append(os.path.join(root, file))
    return java_files


def parse_java_file(file_path, symbol_listener, if_listener=None):
    input_stream = FileStream(file_path, encoding="utf-8")
    lexer = JavaLexer(input_stream)
    stream = CommonTokenStream(lexer)
    parser = JavaParserLabeled(stream)
    tree = parser.compilationUnit()
    # listener = listener_class()
    walker = ParseTreeWalker()
    # walker.walk(listener, tree)
    walker.walk(symbol_listener, tree)
    if if_listener:
        walker.walk(if_listener, tree)


# def main(args):
    # # Hardcoded path to the directory containing Java files
    # path_to_java_files = "C:/Users/98910/Desktop/all_example_for_type_checking/article_example/1"
    #
    # java_files = get_all_java_files(path_to_java_files)
    # if not java_files:
    #     print("No Java files found in the provided directory.")
    #     return
    #
    # for java_file in java_files:
    #     print(f"\nParsing {java_file}")
    #     try:
    #         parse_java_file(java_file, ConditionalStatementsListener)  # or StrategyPatternRefactoringListener
    #     except Exception as e:
    #         print(f"Error parsing {java_file}: {e}")
    #
    #     # Step 1: Load input source into stream
    #     begin_time = time()
    #     stream = FileStream(args.file, encoding='utf8', errors='ignore')
    #     # input_stream = StdinStream()
    #     print('Input stream:')
    #     print(stream)
    #
    #     # Step 2: Create an instance of AssignmentStLexer
    #     lexer = JavaLexer(stream)
    #     # Step 3: Convert the input source into a list of tokens
    #     token_stream = CommonTokenStream(lexer)
    #     # Step 4: Create an instance of the AssignmentStParser
    #     parser = JavaParserLabeled(token_stream)
    #     parser.getTokenStream()
    #     # Step 5: Create parse tree
    #     parse_tree = parser.compilationUnit()
    #     # Step 6: Create an instance of the refactoringListener, and send as a parameter the list of tokens to the class
    #     # my_listener = StrategyPatternRefactoringListener(common_token_stream=token_stream,
    #     #                                                  method_identifier='getCharge')
    #     # #                                                     method_identifier='read')
    #     # #                                                     method_identifier='write')
    #
    #     # walker = ParseTreeWalker()
    #     # walker.walk(t=parse_tree, listener=my_listener)
    #
    #     print('Compiler result:')
    #     # print(my_listener.token_stream_rewriter.getDefaultText())



if __name__ == "__main__":
    # argparser = argparse.ArgumentParser()
    # argparser.add_argument(
    #     '-n', '--file',
    #     help='Input source', default=r'C:\Users\98910\Desktop\all_example_for_type_checking\Video_Store_7\Video_Store_7\Movie.java')
    # #        help = 'Input source', default = r'StrategyExample1.java')
    # #        help = 'Input source', default = r'StrategyExample2.java')
    # args_ = argparser.parse_args()
    # main(args_)
    project_path = "C:/Users/98910/Desktop/all_example_for_type_checking/Telephone_Call/Telephone_Call"

    symbol_listener = SymbolTableListener()

    # 1️⃣ First pass: build symbol table
    for file in get_all_java_files(project_path):
        parse_java_file(file, symbol_listener)

    print("Abstract classes:", symbol_listener.abstract_classes)
    print("Subclass map:", symbol_listener.subclasses)

    # 2️⃣ Second pass: detect instanceof-based type checks
    if_listener = ConditionalStatementsListener(symbol_listener.abstract_classes, symbol_listener.subclasses, symbol_listener.abstract_methods)
    for file in get_all_java_files(project_path):
        parse_java_file(file, symbol_listener, if_listener)

    print("\n=== Type Checking Smells Detected ===")
    for smell in if_listener.detected_smells:
        print(
            f"Line {smell['line']}: variable `{smell['variable']}` checked if {smell['super']} instanceof {smell['sub']}")