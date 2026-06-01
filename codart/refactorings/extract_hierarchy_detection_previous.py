import os
import re
from antlr4 import *
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class TypeCheckingSmell:
    package: str
    class_name: str
    method: str
    line: int
    kind: str
    condition: str | None = None


class SymbolTableListener(JavaParserLabeledListener):
    def __init__(self):
        self.class_modifiers = []
        self.abstract_classes = set()
        self.subclasses = {}  # {superclass: [subclasses]}
        self.current_class = None
        self.static_constants = {}  # {class: [static constant names]}
        self.abstract_methods = []  # {class: [abstract method names]}
        self.current_is_abstract = False

    def enterClassOrInterfaceModifier(self, ctx: JavaParserLabeled.ClassOrInterfaceModifierContext):
        self.class_modifiers = ctx.getText()

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        class_name = ctx.IDENTIFIER().getText()
        # Track superclass relationships
        if ctx.IMPLEMENTS():
            superclass = ctx.typeList().getText()
            self.abstract_classes.add(superclass)
            self.subclasses.setdefault(superclass, []).append(class_name)
        if ctx.EXTENDS():
            superclass = ctx.typeType().getText()
            self.abstract_classes.add(superclass)
            self.subclasses.setdefault(superclass, []).append(class_name)

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        # modifiers = [m.getText() for m in ctx.parentCtx.modifier()]
        # if "static" in modifiers and "final" in modifiers:
        #     if self.current_class:
        #         var_name = ctx.variableDeclarators().variableDeclarator(0).variableDeclaratorId().getText()
        #         self.static_constants[self.current_class].append(var_name)
        parent = ctx.parentCtx
        grandparent = parent.parentCtx

        modifiers = []
        if hasattr(grandparent, "modifier"):  # classBodyDeclaration likely
            modifiers = [m.getText() for m in grandparent.modifier()]
        elif hasattr(parent, "modifier"):
            modifiers = [m.getText() for m in parent.modifier()]

        # Now safely use modifiers
        # Example: store or check them
        field_name = ctx.variableDeclarators().variableDeclarator(0).variableDeclaratorId().IDENTIFIER().getText()
        # print("Field:", field_name, "Modifiers:", modifiers)

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        method_name = ctx.IDENTIFIER().getText()
        method_body = ctx.methodBody()
        # Check if method has Nobody (i.e., abstract methods)
        if method_body is None or method_body.getText() == ";":
            self.abstract_methods.append(method_name)
            # print(f"Found abstract method '{self.abstract_methods}' in abstract class '{self.abstract_classes}'")
        if self.current_is_abstract:
            modifiers = [m.getText() for m in ctx.parentCtx.modifier()]
            if "abstract" in modifiers:
                method_name = ctx.IDENTIFIER().getText()
                self.abstract_methods[self.current_class].append(method_name)


class MissingHierarchyListener(JavaParserLabeledListener):
    def __init__(self, abstract_classes, subclasses, abstract_methods):
        self.enter_class = False
        self.class_fields = set()
        self.static_fields = []
        self.abstract_classes = abstract_classes
        self.parameters = []
        self.enter_method = False
        self.method_identifier = ""
        self.class_identifier = ""
        self.package_identifier = ""
        self.abstract_method = []
        self.current_abstract = None
        self.getters = {}  # key = methodName, value = fieldName
        self.enum_constants = []
        self.fields = []
        self.literals = []
        self.if_else = False
        self.else_count = 0
        self.if_conditions = []
        self.visited_methods = set()
        self.operators = ["==", "!=", "<=", ">=", "instanceof"]
        self.switch = False
        self.switch_condition = []
        self.switch_label = []

        self.subclasses = subclasses
        self.abstract_methods = abstract_methods
        self.detected_smells = []
        self.rtti_smells = []
        self.abstract_getters = defaultdict(list)
        self.abstract_var_to_type = {}
        self.method_called = []
        self.type_checking_smells: set[TypeCheckingSmell] = set()
        self._if_block_start_line = None
        self.field_types = {}
        self.param_types = {}

    def enterCompilationUnit(self, ctx: JavaParserLabeled.CompilationUnitContext):
        if ctx.packageDeclaration():
            self.package_identifier = ctx.packageDeclaration().getText().replace(";", "").strip()

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.class_fields = set()
        self.static_fields = []
        self.getters = {}
        self.enum_constants = []
        self.enter_class = True
        self.class_identifier = ctx.IDENTIFIER().getText()

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        field_type = ctx.typeType().getText()
        for declarator in ctx.variableDeclarators().variableDeclarator():
            field_name = declarator.variableDeclaratorId().getText()
            self.class_fields.add(field_name)
            self.fields.append(field_name)
            self.field_types[field_name] = field_type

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

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        self.parameters = []
        self.literals = []
        self.enter_method = True
        parameters = []

        formal_params_ctx = ctx.formalParameters()
        if formal_params_ctx:
            param_list_ctx = formal_params_ctx.formalParameterList()
            if param_list_ctx:
                # Process normal parameters (if any)
                if hasattr(param_list_ctx, "formalParameter"):
                    for param in param_list_ctx.formalParameter():
                        param_name = param.variableDeclaratorId().getText()
                        if param.typeType():
                            param_type = param.typeType().getText()
                        else:
                            param_type = "Unknown"
                        self.param_types[param_name] = param_type

                        param_name = param.variableDeclaratorId().getText()
                        # Only track parameters that match abstract classes
                        for superClass in self.abstract_classes:
                            if superClass == param_type:
                                parameters.append((param_type, param_name))
                                self.parameters.append(param_name)

                # Process last parameter if it exists (for varargs)
                if hasattr(param_list_ctx, "lastFormalParameter") and param_list_ctx.lastFormalParameter():
                    param = param_list_ctx.lastFormalParameter()
                    if param.typeType():
                        param_type = param.typeType().getText()
                    else:
                        param_type = "Unknown"

                    param_name = param.variableDeclaratorId().getText()
                    for superClass in self.abstract_classes:
                        if superClass == param_type:
                            parameters.append((param_type, param_name))
                            self.parameters.append(param_name)

        self.method_identifier = ctx.IDENTIFIER().getText()
        parameters = ctx.formalParameters().getText()
        return_type = ctx.typeTypeOrVoid().getText()
        self.abstract_method = ctx.IDENTIFIER().getText()
        method_body = ctx.methodBody()
        # Check if method has Nobody (i.e., abstract methods)
        if method_body is None or method_body.getText() == ";":
            if self.current_abstract:
                self.abstract_getters[self.current_abstract].append(self.abstract_method)
                # print(f"Found abstract method '{self.abstract_method}' in abstract class '{self.current_abstract}'")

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

    def enterEnhancedForControl(self, ctx: JavaParserLabeled.EnhancedForControlContext):
        var_type = ctx.typeType().getText()
        for superClass in self.abstract_classes:
            if superClass == var_type:
                # Extract parameter name
                var_name = ctx.variableDeclaratorId().getText()
                self.parameters.append(var_name)

    def enterMethodCall0(self, ctx: JavaParserLabeled.MethodCall0Context):
        called_method = ctx.getText()
        if called_method in self.abstract_method:
            print("abstract method:", called_method)

    def enterFormalParameter(self, ctx: JavaParserLabeled.FormalParameterContext):
        parameter = ctx.variableDeclaratorId().getText()
        self.fields.append(parameter)

    def enterVariableDeclarator(self, ctx: JavaParserLabeled.VariableDeclaratorContext):
        variable = ctx.variableDeclaratorId().getText()
        if ctx.variableInitializer():
            self.literals.append(variable)
        else:
            self.fields.append(variable)
    # def enterVariableDeclarator(self, ctx):
    #     variable = ctx.variableDeclaratorId().getText()
    #
    #     # if initialized, maybe not literal but local → skip local
    #     if ctx.variableInitializer():
    #         return  # do NOT treat local vars as domain literals
    #
    #     # treat as local field reference if matches class fields
    #     if variable in self.class_fields:
    #         self.fields.append(variable)

    def enterPrimary3(self, ctx: JavaParserLabeled.Primary3Context):
        exp = ctx.getText()
        self.literals.append(exp)
    # def enterPrimary3(self, ctx):
    #     exp = ctx.getText()
    #
    #     # # Skip otherClass.constant forms
    #     # if "." in exp:
    #     #     left = exp.split(".")[0]
    #     #     if left != "this" and left != self.class_identifier:
    #     #         return
    #
    #     if exp not in ("0", "0L", "0.0", "false", "null", "", "this"):  # skip trivial numeric constants
    #         self.literals.append(exp)

    def exitExpression1(self, ctx: JavaParserLabeled.Expression1Context):
        text = ctx.getText()
        if "." in text and text[0].isupper():  # crude but effective enum check
            self.literals.append(text)
        # if "." in text:
        #     left, right = text.split(".", 1)
        #
        #     # Ignore constants from other classes
        #     if left != "this" and left != self.class_identifier:
        #         return
        #
        # self.literals.append(text)

    # def enterStatement2(self, ctx: JavaParserLabeled.Statement2Context):
    #     self.if_else = True
    #     if ctx.ELSE():
    #         self.else_count += 1
    #     condition = ctx.parExpression().expression().getText()
    #     self.if_conditions.append(condition)
    #     if self.method_identifier in self.visited_methods:
    #         return  # Skip redundant calls
    #     self.visited_methods.add(self.method_identifier)
    #     if self.else_count > 0:
    #         for condition in self.if_conditions:
    #             if any(op in condition for op in self.operators):
    #                 lhs, rhs = self.split_condition(condition)
    #                 found = False  # Stop searching once a match is found
    #                 for field in self.fields:
    #                     for literal in self.literals:
    #                         match_direct = (lhs == field and rhs == literal) or (rhs == field and lhs == literal)
    #                         match_getter = (self.is_getter_invocation(lhs, self.getters) and rhs == literal) or \
    #                                        (self.is_getter_invocation(rhs, self.getters) and lhs == literal)
    #                         if match_direct or match_getter:
    #                             print("Found IF/ELSE condition using type field or its getter!", self.method_identifier)
    #                             # print(f"Condition: {condition}")
    #                             # print(f"LHS: {lhs}, RHS: {rhs}")
    #                             # print(f"Field: {field}, Literal: {literal}")
    #                             if match_direct or match_getter:
    #                                 self.record_smell(
    #                                     ctx,
    #                                     kind="IF_ELSE_TYPE_CHECK",
    #                                     condition=condition
    #                                 )
    #                                 break
    #
    #                             found = True
    #                             break
    #                     if found:
    #                         break
    #
    #         # Pattern1 (Shape instanceof Circle)
    #         if "instanceof" in condition:
    #             lhs, rhs = self.split_instanceof(condition)
    #             self.check_type_check(lhs, rhs, ctx.start.line)
    #             if "instanceof" in condition:
    #                 lhs, rhs = self.split_instanceof(condition)
    #                 self.record_smell(
    #                     ctx,
    #                     kind="INSTANCEOF",
    #                     condition=condition
    #                 )
    #
    #
    #         # Pattern 2: getClass() == SubClass.class
    #         elif re.search(r"\.getClass\(\)\s*==\s*\w+\.class", condition):
    #             lhs, rhs = self.split_getclass_equality(condition)
    #             self.check_type_check(lhs, rhs, ctx.start.line)
    #             self.record_smell(ctx, "GETCLASS_EQ", condition)
    #
    #         # Pattern 3: getClass().equals(SubClass.class)
    #         elif re.search(r"\.getClass\(\)\.equals\(\s*\w+\.class\s*\)", condition):
    #             lhs, rhs = self.split_getclass_equals(condition)
    #             self.check_type_check(lhs, rhs, ctx.start.line)
    #             self.record_smell(ctx, "GETCLASS_EQUALS", condition)
    #
    #         # Pattern 4: var.getType() == CONSTANT
    #         elif re.search(r"(\w+)\.(\w+)\(\)\s*==\s*(\w+(\.\w+)?)", condition):
    #             lhs, rhs = self.split_condition(condition)
    #             self.check_encoded_type(lhs, rhs, ctx.start.line)
    #             self.record_smell(ctx, "CONSTANT", condition)
    #
    #     return self.package_identifier, self.class_identifier, self.method_identifier
    def enterStatement2(self, ctx: JavaParserLabeled.Statement2Context):
        self.if_else = True
        if ctx.ELSE():
            self.else_count += 1

        # Store the first line of the if-else block
        if not hasattr(self, "_if_block_start_line") or self._if_block_start_line is None:
            self._if_block_start_line = ctx.start.line

        condition = ctx.parExpression().expression().getText()
        if condition not in self.if_conditions:
            self.if_conditions.append(condition)

    def exitStatement2(self, ctx: JavaParserLabeled.Statement2Context):
        """
        Record only one smell per if-else block, using the line of the first 'if'.
        """
        if self.if_else and self.else_count > 0:
            has_type_check = False
            for cond in self.if_conditions:
                # Remove parentheses and whitespace
                cond_clean = cond.strip("() ").strip()
                if cond_clean in self.fields or cond_clean in self.parameters:
                    field_type = self.field_types.get(cond_clean)  # get the type of the field
                    if field_type == "boolean":
                        continue  # skip this condition

                # Skip boolean parameters
                if cond_clean in self.param_types:
                    if self.param_types[cond_clean] == "boolean":
                        continue

                if re.match(r'^".*"\s*\+\s*.*$', cond_clean):
                    continue

                # direct field/literal or getter
                for field in self.fields:
                    for literal in self.literals:
                        if (field in cond_clean and literal in cond_clean) or \
                                any(getter in cond_clean for getter in self.getters):
                            has_type_check = True
                            break
                    if has_type_check:
                        break
                if has_type_check:
                    break
                # instanceof
                if "instanceof" in cond:
                    lhs, rhs = self.split_instanceof(cond)
                    if lhs in self.parameters:
                        has_type_check = True
                        break

                # getClass() patterns
                if re.search(r"\.getClass\(\)\s*==\s*\w+\.class", cond):
                    has_type_check = True
                    break
                if re.search(r"\.getClass\(\)\.equals\(\s*\w+\.class\s*\)", cond):
                    has_type_check = True
                    break
                # encoded type
                if re.search(r"(\w+)\.(\w+)\(\)\s*==\s*(\w+(\.\w+)?)", cond):
                    lhs, rhs = self.split_condition(cond)
                    # Skip trivial or non-type RHS values
                    if rhs in {"null", "0", "0L", "0.0", "false", "true", "this"}:
                        continue
                    # Only consider LHS if it's a field or getter
                    if lhs.split(".")[0] not in self.fields and not self.is_getter_invocation(lhs, self.getters):
                        continue
                    has_type_check = True
                    break

            if has_type_check:
                self.record_smell(
                    ctx,
                    kind="IF_ELSE_TYPE_CHECK",
                    condition=" | ".join(self.if_conditions),
                    line=self._if_block_start_line  # use first if line
                )

        # Reset temporary state
        self.if_else = False
        self.else_count = 0
        self.if_conditions.clear()
        self._if_block_start_line = None

    def enterStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        self.switch = True
        statement = ctx.SWITCH()
        if statement:
            condition = ctx.parExpression().expression().getText()
            if '.' in condition:
                condition = condition.split('.')[-1]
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
                    if field in self.switch_condition and f"case{literal}:" in self.switch_label:
                        self.record_smell(
                            ctx,
                            kind="SWITCH_TYPE_CHECK",
                            condition=" ".join(self.switch_condition)
                        )

                    return self.method_identifier
                for getter in self.getters:
                    if f"{getter}()" in self.switch_condition and f"case{literal}:" in self.switch_label:
                        # print("...", getter, self.switch_condition)
                        self.switch = False
                        print("Found Switch statement involving type field getter!", self.method_identifier)
                        if f"{getter}()" in self.switch_condition and f"case{literal}:" in self.switch_label:
                            self.record_smell(
                                ctx,
                                kind="SWITCH_GETTER_TYPE_CHECK",
                                condition=" ".join(self.switch_condition)
                            )
                        return self.package_identifier, self.class_identifier, self.method_identifier

    def exitMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        self.enter_method = False

        self.parameters.clear()
        self.literals.clear()

    def exitClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.enter_class = False
        self.class_fields.clear()
        self.getters.clear()
        self.fields.clear()

    def split_condition(self, condition: str):
        """
        Split the condition into left-hand side (lhs) and right-hand side (rhs).
        """
        for op in ["==", "!=", "<=", ">="]:
            if op in condition:
                return condition.split(op)
        return "", ""

    def is_getter_invocation(self, expr: str, known_getters: dict) -> bool:
        """
        Check if the expression looks like a getter invocation.
        Accepts forms like: phone.getType(), this.getType(), getType()
        """
        for getter in known_getters.keys():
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
                    self.detected_smells.append({
                        "line": line,
                        "super": superClass,
                        "sub": rhs,
                        "variable": lhs
                    })

    def record_smell(self, ctx, kind: str, condition: str | None = None, line: int | None = None):
        self.type_checking_smells.add(
            TypeCheckingSmell(
                package=self.package_identifier,
                class_name=self.class_identifier,
                method=self.method_identifier,
                line=line if line is not None else ctx.start.line,  # use provided line if given
                kind=kind,
                condition=condition
            )
        )


def get_all_java_files(directory):
    java_files = []
    for root, _, files in os.walk(directory):
        for file in files:
            if file.endswith(".java"):
                java_files.append(os.path.join(root, file))
    return java_files


def parse_java_file(file_path, symbol_listener, if_listener=None):
    input_stream = FileStream(file_path, encoding="utf-8", errors="ignore")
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


if __name__ == "__main__":
    project_path = "F:/benchmarks-proposal/java-corpus/bcel-5.2"
    symbol_listener = SymbolTableListener()
    # Build symbol table
    for file in get_all_java_files(project_path):
        parse_java_file(file, symbol_listener)
    # print("Abstract classes:", symbol_listener.abstract_classes)
    # print("Subclass map:", symbol_listener.subclasses)
    # Detect type checks
    if_listener = MissingHierarchyListener(symbol_listener.abstract_classes,
                                           symbol_listener.subclasses,
                                           symbol_listener.abstract_methods)
    for file in get_all_java_files(project_path):
        parse_java_file(file, symbol_listener, if_listener)
    # print("\n=== Type Checking Smells Detected ===")
    # for smell in if_listener.detected_smells:
    #     print(
    #         f"Line {smell['line']}: variable `{smell['variable']}` checked if "
    #         f"{smell['super']} instanceOf {smell['sub']}")

    print("\n=== Type Checking Smells Detected in ===")
    # for smell in sorted(
    #         if_listener.type_checking_smells,
    #         key=lambda s: (s.package, s.class_name, s.method, s.line)
    # ):
    #     print(
    #         f"package: {smell.package}\n"
    #         f"class: {smell.class_name}\n"
    #         f"method: {smell.method}\n"
    #         f"(line {smell.line}) --> [{smell.kind}]"
    #     )
    smells = sorted(
        if_listener.type_checking_smells,
        key=lambda s: (s.package, s.class_name, s.method, s.line)
    )
    print(f"Total smells detected: {len(smells)}\n")
    for smell in smells:
        print(
            f"package: {smell.package}\n"
            f"class: {smell.class_name}\n"
            f"method: {smell.method}\n"
            f"(line {smell.line}) --> [{smell.kind}]"
        )
