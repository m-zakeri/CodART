import argparse
import re
from collections import defaultdict
from time import time
import os
from antlr4 import *
from antlr4.TokenStreamRewriter import TokenStreamRewriter

from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener

class FieldUsageListener(JavaParserLabeledListener):
    """
    Detects whether a method uses instance (private) fields.
    You can query uses_instance_fields after walking the tree.
    """
    def __init__(self, method_identifier: str = None):
        super().__init__()
        self.current_class = None
        self.current_method = None
        self.method_identifier = method_identifier
        self.private_fields = {}  # field_name -> type
        self.class_fields = set()
        self.uses_instance_fields = False

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.current_class = ctx.IDENTIFIER().getText()
        self.private_fields.clear()
        self.class_fields.clear()

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        # Collect all fields
        for declarator in ctx.variableDeclarators().variableDeclarator():
            field_name = declarator.variableDeclaratorId().getText()
            self.class_fields.add(field_name)

        # Only private fields
        class_body_decl = ctx.parentCtx.parentCtx
        modifiers = []
        if hasattr(class_body_decl, "modifier"):
            modifiers = [m.getText() for m in class_body_decl.modifier()]
        if "private" in modifiers:
            for declarator in ctx.variableDeclarators().variableDeclarator():
                field_name = declarator.variableDeclaratorId().getText()
                field_type = ctx.typeType().getText()
                self.private_fields[field_name] = field_type

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        name = ctx.IDENTIFIER().getText()
        if self.method_identifier is None or name == self.method_identifier:
            self.current_method = name
            self.uses_instance_fields = False  # reset for this method

    def enterExpression0(self, ctx: JavaParserLabeled.Expression0Context):
        if not self.current_method:
            return

        text = ctx.getText()
        for field in self.private_fields:
            if field in text:
                self.uses_instance_fields = True

    def get_uses_instance_fields(self) -> bool:
        return self.uses_instance_fields





class StrategyPatternRefactoringListenerForSwitch(JavaParserLabeledListener):
    """
    Implementing State/Strategy pattern to refactor type checking
    """

    def __init__(self, common_token_stream: CommonTokenStream = None, method_identifier: str = None):
        """
        :param common_token_stream:
        """
        self.package_name = ""
        self.methods = {}
        self.modified_methods = {}
        self.i = 0
        self.enter_method = False
        self.token_stream = common_token_stream
        self.method_identifier = method_identifier
        self.class_identifier = ""
        self.method_identifie = ""
        self.enter_class = False
        self.method_selected = False
        self.if_else = False
        self.switch = False
        self.inputPara = False
        self.newClasses = ""
        self.interface = ""
        self.abstractClass = ""
        self.para = ""
        self.switch_condition = ""
        self.switch_label = ""
        self.newPara = []
        self.oldPara = []
        self.typePara = []
        self.body = ""
        self.old_method_Declaration = ""
        self.modified_old_method_Declaration = ""
        self.new_method_Declaration = ""
        self.old_method_Declaration_with_body = ""
        self.new_abstract_method_declaration = ""
        self.getter_Declaration = []
        self.new_sub_class = ""
        self.class_fields = set()
        self.getters = {}
        self.filtered_methods = ""
        self.method_name = ""
        self.current_method = None
        self.method_return = ""
        self.local_vars = []
        self.new_abstract_method = ""
        self.private_fields = {}
        self.method_returns = defaultdict(list)
        self.method_return = None
        self.pending_cases = []
        self.generated_subclasses = []
        self.case_has_return = False
        self.final_method_return = None
        self.uses_instance_fields = False
        self.injected_params = False
        self.instance_fields = set()
        self.current_case_instance_fields = set()
        self.label_text = ""
        self.local_variables = set()  # initialize
        self.method_parameters = set()  # initialize
        self.static_fields = set()
        self.field_contexts = {}
        self.method_contexts = {}
        self.switch_stmt_ctx = {}
        self.switch_condition_name = ""
        self.selected_method_ctx = {}
        self.switch_method_name = ""
        self.old_method_decls_with_body_per_case = {}

        # Move all the tokens in the source code in a buffer, token_stream_rewriter.
        if common_token_stream is not None:
            self.token_stream_rewriter = TokenStreamRewriter(common_token_stream)
        else:
            raise TypeError('common_token_stream is None')

    def enterCompilationUnit(self, ctx: JavaParserLabeled.CompilationUnitContext):
        self.package_name = ""
        if ctx.packageDeclaration():
            self.package_name = ctx.packageDeclaration().getText().replace(";", "").strip()

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.enter_class = True
        self.class_identifier = ctx.IDENTIFIER().getText()

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        for declarator in ctx.variableDeclarators().variableDeclarator():
            field_name = declarator.variableDeclaratorId().getText()
            self.class_fields.add(field_name)
            # Save context for later type replacement
            if not hasattr(self, "field_contexts"):
                self.field_contexts = {}
            self.field_contexts[field_name] = ctx

        # Save class field names
        for declarator in ctx.variableDeclarators().variableDeclarator():
            field_name = declarator.variableDeclaratorId().getText()
            self.class_fields.add(field_name)

        # Go up to classBodyDeclaration
        class_body_decl = ctx.parentCtx.parentCtx
        modifiers = []
        if hasattr(class_body_decl, "modifier"):
            modifiers = [m.getText() for m in class_body_decl.modifier()]
        if "private" in modifiers:
            field_type = ctx.typeType().getText()
            var_decl = ctx.variableDeclarators().variableDeclarator(0)
            field_name = var_decl.variableDeclaratorId().getText()
            self.private_fields[field_name] = field_type
            # print(f"Collected private field: {field_name} ({field_type})")
        if "static" in modifiers:
            var_decl = ctx.variableDeclarators().variableDeclarator(0)
            field_name = var_decl.variableDeclaratorId().getText()
            self.static_fields.add(field_name)

    def enterExpression0(self, ctx: JavaParserLabeled.Expression0Context):
        if not self.current_method:
            return

        name = ctx.getText()

        # skip qualified access
        if "." in name:
            return

        # skip locals, parameters, static fields
        if name in self.local_variables or name in self.method_parameters or name in self.static_fields:
            return

        # check exact match against instance fields
        if name in self.private_fields:
            self.uses_instance_fields = True
            self.instance_fields.add(name)
            self.current_case_instance_fields.add(name)
            print("instance_fields", self.current_case_instance_fields)

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        if ctx.IDENTIFIER().getText() == self.method_identifier:
            self.selected_method_ctx = ctx
            self.switch_method_name = ctx.IDENTIFIER().getText()

        method_name = ctx.IDENTIFIER().getText()
        self.method_contexts[method_name] = ctx

        name = ctx.IDENTIFIER().getText()
        if self.method_identifier is None or name == self.method_identifier:
            self.current_method = name
            self.uses_instance_fields = False  # reset for this method

        grand_parent_ctx = ctx.parentCtx.parentCtx
        # self.method_selected = False
        if ctx.IDENTIFIER().getText() == self.method_identifier:
            self.current_method = ctx.IDENTIFIER().getText()
            self.method_returns[self.current_method] = []
            self.local_vars = []
            self.enter_method = True
            self.method_selected = True
            self.old_method_Declaration = (self.token_stream_rewriter
                                           .getText("", grand_parent_ctx
                                                    .modifier(0).start.tokenIndex,
                                                    ctx.formalParameters().stop.tokenIndex))

            print("Old declaration of method:", self.old_method_Declaration)
            self.modified_old_method_Declaration = self.old_method_Declaration


        method_name = ctx.IDENTIFIER().getText()
        method_decl = self.token_stream_rewriter.getText("",
                                                         grand_parent_ctx.modifier(0).start.tokenIndex,
                                                         ctx.formalParameters().stop.tokenIndex)
        # print("III", method_name, method_decl)
        self.methods[method_name] = method_decl

        # Determine start and stop indices for the method declaration
        if grand_parent_ctx.modifier():
            start_index = grand_parent_ctx.modifier(0).start.tokenIndex
        else:
            start_index = ctx.start.tokenIndex
        stop_index = ctx.formalParameters().stop.tokenIndex

        # Insert the 'abstract' keyword before the return type (or before the method name if no type)
        # if ctx.typeTypeOrVoid():
        #     insert_pos = ctx.typeTypeOrVoid().start.tokenIndex
        # else:
        #     insert_pos = ctx.IDENTIFIER().symbol.tokenIndex
        #
        # self.token_stream_rewriter.insertBefore(
        #     program_name=self.token_stream_rewriter.DEFAULT_PROGRAM_NAME,
        #     index=insert_pos,
        #     text="abstract "
        # )
        #
        # # Get the modified method declaration text
        # method_decl_with_abstract = self.token_stream_rewriter.getText(
        #     program_name=self.token_stream_rewriter.DEFAULT_PROGRAM_NAME,
        #     start=start_index,
        #     stop=stop_index
        # )
        # # Save the modified version
        # self.modified_methods[method_name] = method_decl_with_abstract

    def enterFormalParameter(self, ctx):
        param_name = ctx.variableDeclaratorId().getText()
        self.method_parameters.add(param_name)

    def enterLocalVariableDeclaration(self, ctx: JavaParserLabeled.LocalVariableDeclarationContext):
        for decl in ctx.variableDeclarators().variableDeclarator():
            var_name = decl.variableDeclaratorId().getText()
            self.local_variables.add(var_name)
        print("***")
        if not self.current_method:
            return

        var_type = ctx.typeType().getText()
        declarator = ctx.variableDeclarators().variableDeclarator(0)
        var_name = declarator.variableDeclaratorId().getText()

        # 1️⃣ Collect locals (OLD behavior preserved)
        if (var_type, var_name) not in self.local_vars:
            self.local_vars.append((var_type, var_name))

        # # 2️⃣ Inject parameters ONCE
        # if getattr(self, "params_injected", False):
        #     return
        #
        # extra_params = []
        #
        # # ✅ Case 1: locals exist → old behavior
        # if self.local_vars:
        #     extra_params = [f"{t} {n}" for t, n in self.local_vars]
        #
        # # ✅ Case 2: no locals but uses instance fields → NEW behavior
        # elif self.uses_instance_fields:
        #     receiver_type = self.class_identifier
        #     receiver_name = receiver_type[0].lower() + receiver_type[1:]
        #     extra_params = [f"{receiver_type} {receiver_name}"]
        #
        # else:
        #     return
        #
        # # 3️⃣ Inject into method declaration
        # paren_index = self.old_method_Declaration.find("(")
        # if paren_index == -1:
        #     return
        #
        # before = self.old_method_Declaration[:paren_index + 1]
        # after = self.old_method_Declaration[paren_index + 1:]
        #
        # if after.strip().startswith(")"):
        #     self.modified_old_method_Declaration = (
        #             before + ", ".join(extra_params) + after
        #     )
        # else:
        #     self.modified_old_method_Declaration = (
        #             before + ", ".join(extra_params) + ", " + after
        #     )
        #
        # self.params_injected = True
        #
        # print("Modified declaration (method signature):",
        #       self.modified_old_method_Declaration)

        # if "abstract" not in self.modified_old_method_Declaration:
        #     # insert after visibility modifier if present, otherwise at the beginning
        #     if self.modified_old_method_Declaration.startswith(("public ", "protected ", "private ")):
        #         parts = self.modified_old_method_Declaration.split(" ", 1)
        #         self.new_abstract_method_declaration = parts[0] + " abstract " + parts[1]
        #     else:
        #         self.new_abstract_method_declaration = "abstract " + self.modified_old_method_Declaration
        # print("Modified declaration (modifier):", self.new_abstract_method_declaration)

    # def enterStatement8(self, ctx: JavaParserLabeled.Statement8Context):
    #     if self.method_selected:
    #         self.switch = True
    #         self.switch_condition = ctx.parExpression().expression()
    #         if self.switch_condition.methodCall():
    #             self.method_name = self.switch_condition.methodCall().IDENTIFIER().getText()
    #             # print("xxxx", self.method_name)
    #             if self.method_name.startswith("get") and len(self.method_name) > 3:
    #                 field_guess = self.method_name[3:]
    #                 self.switch_condition = field_guess
    def enterStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        if ctx:
            print("bb")
            self.switch_stmt_ctx = ctx
            self.switch_condition_name = ctx.parExpression().expression().getText()

        if not self.method_selected:
            return
        self.switch = True
        expr = ctx.parExpression().expression()
        self.switch_condition = None  # always store a STRING

        # Case 1: switch(getSomething())
        if hasattr(expr, "methodCall") and expr.methodCall():
            self.method_name = expr.methodCall().IDENTIFIER().getText()

            if self.method_name.startswith("get") and len(self.method_name) > 3:
                self.switch_condition = self.method_name[3:]  # PriceCode
            else:
                self.switch_condition = self.method_name

        # Case 2: switch(type)
        else:
            self.switch_condition = expr.getText()
            self.method_name = f"get{self.switch_condition.capitalize()}"

    # def exitStatement8(self, ctx: JavaParserLabeled.Statement8Context):
    #     if self.method_name in self.methods:
    #         print("zzz", self.methods[self.method_name])
    #         x = self.methods[self.method_name]
    #         # Construct a new method body with return switch_label
    #         return_stmt = f"return {self.switch_label};"
    #         new_body = "{ " + return_stmt + " }"
    #         self.old_method_Declaration2 = x + new_body
    #         print("***", self.old_method_Declaration2)

    # def enterSwitchBlockStatementGroup(self, ctx: JavaParserLabeled.SwitchBlockStatementGroupContext):
    #     self.body = "{"  # Always reset before starting
    #     block_statements = ctx.blockStatement()
    #     if not block_statements:
    #         return
    #
    #     start_index = block_statements[0].start.tokenIndex
    #     stop_index = block_statements[-1].stop.tokenIndex
    #     # Get the full case body text
    #     body_text = self.token_stream_rewriter.getText("", start_index, stop_index).strip()
    #
    #     # Remove trailing "break;" if present
    #     if body_text.endswith("break;"):
    #         # Recompute stop index to before the last statement (break)
    #         stop_index = block_statements[-2].stop.tokenIndex if len(block_statements) > 1 else start_index
    #         body_text = self.token_stream_rewriter.getText("", start_index, stop_index).strip()
    #
    #     # Check if the body is *only* a return statement
    #     # Match things like: "return x;", "return somethingComplicated();" (optionally with spaces)
    #     if re.fullmatch(r"return\s+[^;]+;", body_text):
    #         # Skip storing this case — it's only a return
    #         print("Skipped body (only return):", body_text)
    #         return
    #
    #     # Otherwise, store it
    #     self.body = body_text
    #     # print("Body:", self.body)

    def enterSwitchBlockStatementGroup(self, ctx: JavaParserLabeled.SwitchBlockStatementGroupContext):
        self.body = ""
        self.case_has_return = False

        block_statements = ctx.blockStatement()
        if not block_statements:
            return

        start = block_statements[0].start.tokenIndex
        stop = block_statements[-1].stop.tokenIndex
        body_text = self.token_stream_rewriter.getText("", start, stop).strip()

        # Remove trailing break;
        if body_text.endswith("break;"):
            body_text = body_text[:-6].strip()

        # Detect return inside case
        if re.search(r"\breturn\b", body_text):
            self.case_has_return = True

        self.body = body_text

    def enterSwitchLabel(self, ctx: JavaParserLabeled.SwitchLabelContext):
        # if not self.current_method:
        #     return
        #
        # if getattr(self, "params_injected", False):
        #     return
        #
        # extra_params = []
        #
        # # ✅ Case 1: locals exist
        # if self.local_vars:
        #     extra_params = [f"{t} {n}" for t, n in self.local_vars]
        #
        # # ✅ Case 2: no locals, but instance fields used
        # elif self.uses_instance_fields:
        #     print("$$$$")
        #     receiver_type = self.class_identifier
        #     receiver_name = receiver_type[0].lower() + receiver_type[1:]
        #     extra_params = [f"{receiver_type} {receiver_name}"]
        #
        # else:
        #     return
        #
        # # Inject into method signature
        # paren_index = self.old_method_Declaration.find("(")
        # if paren_index == -1:
        #     return
        #
        # before = self.old_method_Declaration[:paren_index + 1]
        # after = self.old_method_Declaration[paren_index + 1:]
        #
        # if after.strip().startswith(")"):
        #     self.modified_old_method_Declaration = (
        #             before + ", ".join(extra_params) + after
        #     )
        # else:
        #     self.modified_old_method_Declaration = (
        #             before + ", ".join(extra_params) + ", " + after
        #     )
        #
        # self.params_injected = True
        #
        # print("Modified declaration:",
        #       self.modified_old_method_Declaration)


        if not self.method_selected:
            return

        self.switch = True

        # -----------------------------
        # Detect label
        # -----------------------------
        if ctx.expression():
            self.label_text = ctx.expression().getText()
        else:
            self.label_text = "default"

        # -----------------------------
        # 🚫 Skip DEFAULT case
        # -----------------------------
        if self.label_text == "default":
            # Default is not a polymorphic variant
            # Keep it as runtime error / base behavior
            return

        # -----------------------------
        # Normalize label (ENGINEER → Employee.ENGINEER)
        # -----------------------------
        if "." not in self.label_text:
            self.label_text = f"{self.class_identifier}.{self.label_text}"

        # Extract subclass name (ENGINEER)
        self.switch_label = self.to_pascal_case(self.label_text.split(".")[-1])

        # Normalize switch condition (getType → EmployeeType)
        self.switch_condition = self.to_pascal_case(self.switch_condition)

        # -----------------------------
        # Rewrite concrete method body
        # -----------------------------
        if self.method_name in self.methods:
            old_decl = self.methods[self.method_name]
            print("hhhh", old_decl)
            return_stmt = f"return {self.label_text};"
            new_body = "{ " + return_stmt + " }"
            # self.old_method_Declaration_with_body = old_decl + new_body
            self.old_method_decls_with_body_per_case[self.label_text] = old_decl + new_body



        # -----------------------------
        # Rewrite abstract method
        # -----------------------------
        # if self.method_name in self.modified_methods:
        #     abstract_decl = self.modified_methods[self.method_name]
        #     self.new_abstract_method = abstract_decl + ";"
        if self.method_name in self.methods:
            print("eee", )
            abstract_decl = self.methods[self.method_name]
            if "abstract" not in abstract_decl:
                # insert after visibility modifier if present, otherwise at the beginning
                if abstract_decl.startswith(("public ", "protected ", "private ")):
                    parts = abstract_decl.split(" ", 1)
                    abstract_decl = parts[0] + " abstract " + parts[1]
                    self.new_abstract_method = abstract_decl + ";"
                else:
                    abstract_decl = "abstract " + self.modified_old_method_Declaration
                    self.new_abstract_method = abstract_decl + ";"
            print("Modified declaration (modifier):", self.new_abstract_method)


        # -----------------------------
        # Generate subclass
        # -----------------------------

        # self.new_sub_class = (
        #         "\n public class " + self.switch_label +
        #         " extends " + self.switch_condition + " {\n\t"
        #         + self.old_method_Declaration_with_body +
        #         "\n\t" + self.modified_old_method_Declaration
        # )

        # -----------------------------
        # Handle case body
        # -----------------------------
        self.case_has_return = "return" in self.body

        if self.body and self.body[0] != "{":
            self.body = "{\n\t" + self.body + "\n\t}"

        # case_info = {
        #     "label": self.switch_label,
        #     "body": self.body,
        #     "case_has_return": "return" in self.body,
        # }
        # self.pending_cases.append(case_info)

    def exitSwitchBlockStatementGroup(self, ctx:JavaParserLabeled.SwitchBlockStatementGroupContext):
        if self.label_text == "default":
            # Default is not a polymorphic variant
            # Keep it as runtime error / base behavior
            return

        case_info = {
            "label": self.switch_label,
            "switch_label": self.label_text,
            "body": self.body,
            "case_has_return": "return" in self.body,
            "instance_fields": set(self.current_case_instance_fields)
        }
        self.pending_cases.append(case_info)
        self.current_case_instance_fields.clear()

        # self.pending_cases.append({
        #     "header": self.new_sub_class,
        #     "body": self.body,
        #     "case_has_return": self.case_has_return
        # })

    # def enterSwitchLabel(self, ctx: JavaParserLabeled.SwitchLabelContext):
    #     if self.method_selected:
    #         self.switch = True
    #         if ctx.expression():
    #             self.switch_label = ctx.constantExpression.getText().split('.')[-1]
    #         else:
    #             self.switch_label = "default"
    #         # self.switch_label = ctx.expression().IDENTIFIER().getText()  # "Movie.REGULAR"
    #         # print("eee", self.method_name, self.methods)
    #         if self.method_name in self.methods:
    #             x = self.methods[self.method_name]
    #             expr = ctx.expression() if ctx.expression() is not None else None
    #
    #             if expr is not None:
    #                 label_text = expr.getText()
    #             else:
    #                 label_text = "default"
    #
    #             # --- NORMALIZATION ---
    #             if label_text != "default":
    #                 # If unqualified (ENGINEER), prepend class name
    #                 if "." not in label_text:
    #                     label_text = f"{self.class_identifier}.{label_text}"
    #
    #             # Construct a new method body with return switch_label
    #             return_stmt = f"return {label_text};"
    #             new_body = "{ " + return_stmt + " }"
    #             self.old_method_Declaration_with_body = x + new_body
    #
    #         if self.method_name in self.modified_methods:
    #             # Construct a new abstract method without body
    #             y = self.modified_methods[self.method_name]
    #             self.new_abstract_method = y + ";"
    #
    #         self.switch_condition = self.to_pascal_case(self.switch_condition)
    #         self.switch_label = self.to_pascal_case(self.switch_label)
    #         self.new_sub_class = ("\n public class " + self.switch_label + " extends "
    #                               + self.switch_condition + "{\n\t" + self.old_method_Declaration_with_body
    #                               + "\n\t" + self.modified_old_method_Declaration)
    #
    #         # Track if the case body already contains a return
    #         self.case_has_return = "return" in self.body
    #
    #         # Ensure body is properly wrapped
    #         if self.body and self.body[0] != "{":
    #             self.body = "{\n\t" + self.body + "\n\t}"
    #
    #         # Store case in pending_cases along with return flag
    #         self.pending_cases.append({
    #             "header": self.new_sub_class,
    #             "body": self.body,
    #             "case_has_return": self.case_has_return
    #         })

    def to_pascal_case(self, label: str) -> str:
        parts = label.lower().split('_')
        return ''.join(word.capitalize() for word in parts)

    def enterStatement10(self, ctx: JavaParserLabeled.StatementContext):
        if not self.current_method:
            return

        start = ctx.start.tokenIndex
        stop = ctx.stop.tokenIndex
        text = self.token_stream_rewriter.getText("", start, stop).strip()

        # Capture ONLY method-level return
        if text.startswith("return"):
            self.final_method_return = text

    def exitMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        # if "abstract" not in self.modified_old_method_Declaration:
        #     # insert after visibility modifier if present, otherwise at the beginning
        #     if self.modified_old_method_Declaration.startswith(("public ", "protected ", "private ")):
        #         parts = self.modified_old_method_Declaration.split(" ", 1)
        #         self.new_abstract_method_declaration = parts[0] + " abstract " + parts[1]
        #     else:
        #         self.new_abstract_method_declaration = "abstract " + self.modified_old_method_Declaration
        # print("Modified declaration (modifier):", self.new_abstract_method_declaration)

        if not self.current_method:
            return

        if getattr(self, "params_injected", False):
            return

        extra_params = []

        # ✅ Case 1: locals exist
        if self.local_vars:
            extra_params = [f"{t} {n}" for t, n in self.local_vars]

        # ✅ Case 2: no locals, but instance fields used
        elif self.uses_instance_fields:
            receiver_type = self.class_identifier
            receiver_name = receiver_type[0].lower() + receiver_type[1:]
            extra_params = [f"{receiver_type} {receiver_name}"]


        # Inject into method signature
        paren_index = self.old_method_Declaration.find("(")
        if paren_index == -1:
            return  # still invalid method signature, keep this check

        before = self.old_method_Declaration[:paren_index + 1]
        after = self.old_method_Declaration[paren_index + 1:]

        if after.strip().startswith(")"):
            self.modified_old_method_Declaration = before
            if extra_params:
                self.modified_old_method_Declaration += ", ".join(extra_params)
            self.modified_old_method_Declaration += after

            self.new_abstract_method_declaration = self.modified_old_method_Declaration
        else:
            self.modified_old_method_Declaration = before
            if extra_params:
                self.modified_old_method_Declaration += ", ".join(extra_params) + ", "
            self.modified_old_method_Declaration += after

            self.new_abstract_method_declaration = self.modified_old_method_Declaration

        self.params_injected = bool(extra_params)

        print("Modified declaration (method modifier) :",
              self.modified_old_method_Declaration)

        if "abstract" not in self.modified_old_method_Declaration:
            # insert after visibility modifier if present, otherwise at the beginning
            if self.modified_old_method_Declaration.startswith(("public ", "protected ", "private ")):
                parts = self.modified_old_method_Declaration.split(" ", 1)
                self.new_abstract_method_declaration = parts[0] + " abstract " + parts[1]
            else:
                self.new_abstract_method_declaration = "abstract " + self.modified_old_method_Declaration
        print("Modified declaration (modifier):", self.new_abstract_method_declaration)

        for case in self.pending_cases:
            body = case["body"]

            if case["instance_fields"]:
                body = self.rewrite_body_with_receiver(
                    body,
                    receiver_name
                )

            if body and body[0] != "{":
                body = "{\n\t" + body + "\n\t}"

            # new_sub_class = (
            #         "\n public class " + case["label"] +
            #         " extends " + self.switch_condition + " {\n\t"
            #         + self.old_method_Declaration_with_body +
            #         "\n\t" + self.modified_old_method_Declaration
            # )
            case_label = case["switch_label"]
            label = case["label"]

            new_sub_class = (
                    "\n public class " + label +
                    " extends " + self.switch_condition + " {\n\t"
                    + self.old_method_decls_with_body_per_case[case_label] +
                    "\n\t" + self.modified_old_method_Declaration
            )

            self.generated_subclasses.append({
                "header": new_sub_class,
                "body": body,
                "case_has_return": case["case_has_return"]
            })

    # def exitMethodDeclaration(self, ctx):
    #     if not self.method_selected:
    #         return
    #
    #     # Decide parameters
    #     extra_params = []
    #
    #     if self.local_vars:
    #         # Old behavior preserved
    #         extra_params = [f"{t} {n}" for t, n in self.local_vars]
    #
    #     elif self.uses_instance_fields:
    #         # NEW behavior for Employee example
    #         receiver_type = self.class_identifier
    #         receiver_name = receiver_type.lower()
    #         extra_params = [f"{receiver_type} {receiver_name}"]
    #
    #     if not extra_params:
    #         return
    #
    #     # Inject into method signature
    #     paren_index = self.old_method_Declaration.find("(")
    #     if paren_index == -1:
    #         return
    #
    #     before = self.old_method_Declaration[:paren_index + 1]
    #     after = self.old_method_Declaration[paren_index + 1:]
    #
    #     if after.strip().startswith(")"):
    #         self.modified_old_method_Declaration = (
    #                 before + ", ".join(extra_params) + after
    #         )
    #     else:
    #         self.modified_old_method_Declaration = (
    #                 before + ", ".join(extra_params) + ", " + after
    #         )
    #
    #     print("✔ Injected method signature:",
    #           self.modified_old_method_Declaration)
    #
    #     # Reset flags
    #     self.local_vars.clear()
    #     self.uses_instance_fields = False

    def exitClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        if self.method_selected and self.switch:
            for case in self.generated_subclasses:
                body = case["body"]

                # Append method-level return ONLY if case has no return
                if not case.get("case_has_return", False) and getattr(self, "final_method_return", None):
                    # Ensure proper indentation
                    body = body.rstrip("}") + f"\t\t{self.final_method_return}\n}}"

                self.newClasses += case["header"] + body + "\n}"

            self.generated_subclasses.clear()

            # Build abstract class
            self.abstractClass = (
                f"\npublic abstract class {self.switch_condition} {{\n\t"
                f"{self.new_abstract_method}\n\t"
                f"{self.new_abstract_method_declaration};\n}}"
            )

            print("New subclasses:", self.newClasses)
            print("Abstract class:", self.abstractClass)

        self.enter_method = False
        self.method_selected = False
        self.enter_class = False

        # -----------------------------
        # Step 1: Replace int type with Type
        # -----------------------------
        # Find token indices for 'private int type;'
        # Step 1: replace type variable

        self.replace_type_variable()

        # Step 2: replace switch with delegation
        if self.switch:
            # Assuming last Statement8Context is the switch
            self.replace_switch_with_delegation()

        # Reset
        self.pending_cases.clear()
        self.switch = False

    def rewrite_body_with_receiver(self, body, receiver_name):
        for field in self.instance_fields:
            body = re.sub(
                rf"\b{field}\b",
                f"{receiver_name}.{field}",
                body
            )
        return body

    def replace_type_variable(self):
        """
        Replace any int/enum field used as a type in a switch with the new abstract class type.
        This modifies:
          1. Field declaration type
          2. Getter return type
          3. Setter parameter type
        Handles both void and non-void methods and works for any field used as switch condition.
        """
        abstract_type = self.switch_condition  # the new abstract class type

        for field_name, field_type in self.private_fields.items():
            # Only replace if this field was used in the switch
            if field_name.lower() == self.switch_condition.lower():

                # 1️⃣ Replace field declaration type
                field_ctx = self.field_contexts.get(field_name)
                if field_ctx:
                    start = field_ctx.typeType().start.tokenIndex
                    stop = field_ctx.typeType().stop.tokenIndex
                    self.token_stream_rewriter.replaceRange(start, stop, abstract_type)
                    print(f"Replaced field '{field_name}' type '{field_type}' with '{abstract_type}'")

                # 2️⃣ Replace getter return type
                getter_name = f"get{field_name[0].upper() + field_name[1:]}"
                getter_ctx = self.method_contexts.get(getter_name)
                print("YYY", getter_ctx)
                if getter_ctx:
                    result_ctx = getter_ctx.typeTypeOrVoid()
                    if result_ctx.typeType:  # non-void getter
                        start = result_ctx.typeType().start.tokenIndex
                        stop = result_ctx.typeType().stop.tokenIndex
                        self.token_stream_rewriter.replaceRange(start, stop, abstract_type)
                        print(f"Replaced getter '{getter_name}' return type with '{abstract_type}'")

                # 3️⃣ Replace setter parameter type
                setter_name = f"set{field_name[0].upper() + field_name[1:]}"
                setter_ctx = self.method_contexts.get(setter_name)
                if setter_ctx:
                    param_list_ctx = setter_ctx.formalParameters().formalParameterList()
                    if param_list_ctx:
                        for param in param_list_ctx.formalParameter():
                            param_name = param.variableDeclaratorId().IDENTIFIER().getText()
                            if param_name == field_name:
                                start = param.typeType().start.tokenIndex
                                stop = param.typeType().stop.tokenIndex
                                self.token_stream_rewriter.replaceRange(start, stop, abstract_type)
                                print(f"Replaced setter '{setter_name}' parameter type with '{abstract_type}'")

    def replace_switch_with_delegation(self):
        """
        Replace the switch statement inside the selected method
        with delegation to the abstract type object.

        switch(type) { ... default: X; }
        ⟶
        if (type != null) {
            type.m();
        } else {
            X;
        }
        """

        if not self.switch_stmt_ctx or not self.selected_method_ctx:
            print("ee", self.switch_stmt_ctx, self.selected_method_ctx)
            return

        type_var = self.switch_condition_name  # e.g., "type"
        method_name = self.switch_method_name  # e.g., "m"

        # --------------------------------------------------
        # 1️⃣ Extract default case body (if exists)
        # --------------------------------------------------
        default_body = ""

        for block in self.switch_stmt_ctx.switchBlockStatementGroup():
            for label in block.switchLabel():
                if label.DEFAULT():
                    # collect all statements inside default
                    stmts = block.blockStatement()
                    default_body = "\n".join(
                        stmt.getText() for stmt in stmts
                    )

        # fallback default behavior
        if not default_body:
            default_body = "// no default behavior"

        # --------------------------------------------------
        # 2️⃣ Build delegation code
        # --------------------------------------------------
        delegation_code = (
            f"if ({type_var} != null) {{\n\t\t"
            f"    {type_var}.{method_name}();\n\t"
            f"}} else {{\n\t"
            f"    {default_body}\n\t\t"
            f"}}"
        )

        # --------------------------------------------------
        # 3️⃣ Replace the entire switch statement
        # --------------------------------------------------
        start = self.switch_stmt_ctx.start.tokenIndex
        stop = self.switch_stmt_ctx.stop.tokenIndex

        self.token_stream_rewriter.replaceRange(start, stop, delegation_code)

        print(
            f"Replaced switch in method '{method_name}' "
            f"with delegation to '{type_var}'"
        )

    # def replace_switch_with_delegation(self, ctx, switch_var):
    #     """
    #     Replace a switch statement with polymorphic delegation.
    #     Only replaces the switch block itself, not the whole method or class.
    #
    #     :param ctx: Statement8Context (the switch statement)
    #     :param switch_var: variable used in the switch (e.g., 'type')
    #     """
    #
    #     # Check if switch has a block
    #     if not hasattr(ctx, "block") or ctx.block() is None:
    #         print("No switch block found, skipping replacement")
    #         return
    #
    #     # Get start and stop tokens of the switch block (the braces)
    #     block_ctx = ctx.block()  # this is the switch's block
    #     start = block_ctx.start.tokenIndex
    #     stop = block_ctx.stop.tokenIndex
    #
    #     # Replace with simple delegation
    #     delegation_code = f"{switch_var}.m();"
    #
    #     self.token_stream_rewriter.replaceRange(start, stop, delegation_code)
    #     print(f"Replaced switch block at tokens {start}-{stop} with '{delegation_code}'")

    def write_generated_strategy_files(self, base_dir: str):
        """
        Write all generated subclasses into the **same package** as the base class.
        """
        # Compute folder based on package
        package_path = ""
        if self.package_name:
            package_path = self.package_name.replace("package ", "").replace(";", "").replace(".", os.sep)
        output_dir = os.path.join(base_dir, package_path)
        os.makedirs(output_dir, exist_ok=True)

        # Write each generated subclass
        for case in self.generated_subclasses:
            class_name = case["label"]
            file_path = os.path.join(output_dir, f"{class_name}.java")
            with open(file_path, "w", encoding="utf8") as f:
                if self.package_name:
                    f.write(self.package_name + ";\n\n")
                f.write(case["header"])
                f.write(case["body"])
            print(f"Wrote {file_path}")


# def main(args):
#     # Step 1: Load input source into stream
#     begin_time = time()
#     stream = FileStream(args.file, encoding='utf8', errors='ignore')
#     # input_stream = StdinStream()
#     #print('Input stream:')
#    # print(stream)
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
#     my_listener = StrategyPatternRefactoringListenerForSwitch(common_token_stream=token_stream,
#                                                      method_identifier='m')
#     #                                                     method_identifier='read')
#     #                                                     method_identifier='write')
#
#     # Write generated Strategy/State classes into separate files
#     my_listener.write_generated_strategy_files(
#         output_dir="C:/Users/98910/Desktop/strategy/generated"
#     )
#
#     walker = ParseTreeWalker()
#     walker.walk(t=parse_tree, listener=my_listener)
#
#     print('Compiler result:')
#     print(my_listener.token_stream_rewriter.getDefaultText())
#
#     with open('C:/Users/98910/Desktop/strategy/Movie.refactored.java', mode='w', newline='') as f:
#         #    with open('StrategyExample1.refactored.java', mode='w', newline='') as f:
#         #    with open('StrategyExample2.refactored.java', mode='w', newline='') as f:
#         f.write(my_listener.token_stream_rewriter.getDefaultText())
#
#     end_time = time()
#     print("execute time : ", end_time - begin_time)

def main(args):
    begin_time = time()

    # Step 1: Load input source
    stream = FileStream(args.file, encoding='utf8', errors='ignore')

    # Step 2: Lexer
    lexer = JavaLexer(stream)

    # Step 3: Token stream
    token_stream = CommonTokenStream(lexer)

    # Step 4: Parser
    parser = JavaParserLabeled(token_stream)

    # Step 5: Parse tree
    parse_tree = parser.compilationUnit()

    # Step 6: Listener
    my_listener = StrategyPatternRefactoringListenerForSwitch(
        common_token_stream=token_stream,
        method_identifier='getCharge'
    )

    # Step 7: Walk tree (THIS populates abstractClass & newClasses)
    walker = ParseTreeWalker()
    walker.walk(t=parse_tree, listener=my_listener)

    # ✅ Step 8: NOW write generated Strategy classes
    # Instead of hard-coded folder
    my_listener.write_generated_strategy_files(
        base_dir=os.path.dirname(args.file)
    )

    # Step 9: Write refactored base class
    refactored_code = my_listener.token_stream_rewriter.getDefaultText()

    print('Compiler result:')
    print(refactored_code)

    with open(
        'C:/Users/98910/Desktop/strategy/Context.refactored.java',
        mode='w',
        newline=''
    ) as f:
        f.write(refactored_code)

    end_time = time()
    print("execute time : ", end_time - begin_time)



# Test driver
if __name__ == '__main__':
    argparser = argparse.ArgumentParser()
    argparser.add_argument(
        '-n', '--file',
        help='Input source', default=r'C:\Users\98910\Desktop\all_example_for_type_checking\Video_Store_7\Video_Store_7\Movie.java')
    #        help = 'Input source', default = r'StrategyExample1.java')
    #        help = 'Input source', default = r'StrategyExample2.java')
    args_ = argparser.parse_args()
    main(args_)