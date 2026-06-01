import argparse
import re
from collections import defaultdict
from time import time

from antlr4 import *
from antlr4.TokenStreamRewriter import TokenStreamRewriter

from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener

class StrategyPatternRefactoringListener(JavaParserLabeledListener):
    """
    Implementing State/Strategy pattern to refactor type checking
    """

    def __init__(self, common_token_stream: CommonTokenStream = None, method_identifier: str = None):
        """
        :param common_token_stream:
        """

        self.getter_signature = None
        self.package_name = None
        self.condition_field = ""
        self.method_identifier = method_identifier
        self.class_identifier = ""
        self.class_fields = set()
        self.private_fields = {}
        self.local_vars = []
        self.old_method_Declaration = ""
        self.new_abstract_method_Declaration = ""
        self.new_abstract_method = ""
        self.method_selected = False
        self.switch = False
        self.switch_condition = ""
        self.method_name = ""
        self.class_methods = {}
        self.getter_declaration = ""
        self.current_method = None
        self.method_returns = {}
        self.method_returns = defaultdict(list)
        self.enter_method = False
        self.methods = {}
        self.methods2 = {}
        self.if_else = False
        self.para = ""
        self.newClasses = ""
        self.body = ""
        self.switch_label = ""
        self.old_method_Declaration2 = ""
        self.new_method_Declaration = ""
        self.inputPara = False
        self.newPara = []
        self.oldPara = []
        self.typePara = []



        self.i = 0
        self.token_stream = common_token_stream
        self.method_identifie = ""

        self.enter_class = False
        self.interface = ""
        self.abstractClass = ""


        self.getter_Declaration = []
        self.new_sub_class = ""
        self.getters = {}
        self.filtered_methods = ""

        self.method_return = ""
        self.pending_cases = []

        self.method_return = None
        self.pending_cases = []
        # Move all the tokens in the source code in a buffer, token_stream_rewriter.
        if common_token_stream is not None:
            self.token_stream_rewriter = TokenStreamRewriter(common_token_stream)
        else:
            raise TypeError('common_token_stream is None')

    def enterPackageDeclaration(self, ctx: JavaParserLabeled.PackageDeclarationContext):
        self.package_name = ctx.qualifiedName().getText()

    def enterCompilationUnit(self, ctx: JavaParserLabeled.CompilationUnitContext):
        self.package_name = ""

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.enter_class = True
        self.class_identifier = ctx.IDENTIFIER().getText()
        print("class name:", self.class_identifier)

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        for declarator in ctx.variableDeclarators().variableDeclarator():
            field_name = declarator.variableDeclaratorId().getText()
            self.class_fields.add(field_name)
            print("class fields:", self.class_fields)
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
            print(f"Collected private field: {field_name} ({field_type})")

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        self.current_method = ctx.IDENTIFIER().getText()
        grand_parent_ctx = ctx.parentCtx.parentCtx
        if ctx.IDENTIFIER().getText() == self.method_identifier:
            self.current_method = ctx.IDENTIFIER().getText()
            self.method_returns[self.current_method] = []
            self.local_vars = []
            self.enter_method = True
            self.method_selected = True
            self.old_method_Declaration = (self.token_stream_rewriter
                                           .getText("", grand_parent_ctx.modifier(0).
                                                    start.tokenIndex,
                                                    ctx.formalParameters()
                                                    .stop.tokenIndex))

            print("old method decleration:", self.old_method_Declaration)

        method_name = ctx.IDENTIFIER().getText()
        method_decl = self.token_stream_rewriter.getText("",
                                                         grand_parent_ctx.modifier(0).start.tokenIndex,
                                                         ctx.formalParameters().stop.tokenIndex)
        self.methods[method_name] = method_decl
        method_name2 = ctx.IDENTIFIER().getText()
        # Determine start and stop indices for the method declaration
        if grand_parent_ctx.modifier():
            start_index = grand_parent_ctx.modifier(0).start.tokenIndex
        else:
            start_index = ctx.start.tokenIndex
        stop_index = ctx.formalParameters().stop.tokenIndex
        # Insert the 'abstract' keyword before the return type (or before the method name if no type)
        if ctx.typeTypeOrVoid():
            insert_pos = ctx.typeTypeOrVoid().start.tokenIndex
        else:
            insert_pos = ctx.IDENTIFIER().symbol.tokenIndex
        self.token_stream_rewriter.insertBefore(
            program_name=self.token_stream_rewriter.DEFAULT_PROGRAM_NAME,
            index=insert_pos,
            text="abstract "
        )
        # Get the modified method declaration text
        method_decl_with_abstract = self.token_stream_rewriter.getText(
            program_name=self.token_stream_rewriter.DEFAULT_PROGRAM_NAME,
            start=start_index,
            stop=stop_index
        )
        # Save the modified version
        self.methods2[method_name2] = method_decl_with_abstract

    def enterLocalVariableDeclaration(self, ctx: JavaParserLabeled.LocalVariableDeclarationContext):
        if self.current_method:
            var_type = ctx.typeType().getText()
            declarator = ctx.variableDeclarators().variableDeclarator(0)
            var_name = declarator.variableDeclaratorId().getText()
            if (var_type, var_name) not in self.local_vars:
                self.local_vars.append((var_type, var_name))
                # Build extra parameters from locals
                extra_params = [f"{t} {n}" for t, n in self.local_vars]
                if extra_params:
                    # Find the first '(' in the method declaration
                    paren_index = self.old_method_Declaration.find("(")
                    if paren_index != -1:
                        before = self.old_method_Declaration[:paren_index + 1]  # include '('
                        after = self.old_method_Declaration[paren_index + 1:]  # everything after '('
                        if after.strip() == ")":
                            # Method originally had no parameters
                            self.old_method_Declaration = before + ", ".join(extra_params) + after
                        else:
                            # Insert extra_params before existing ones
                            self.old_method_Declaration = before + ", ".join(extra_params) + ", " + after
                print("Modified declaration:", self.old_method_Declaration)

                if "abstract" not in self.old_method_Declaration:
                    # insert after visibility modifier if present, otherwise at the beginning
                    if self.old_method_Declaration.startswith(("public ", "protected ", "private ")):
                        parts = self.old_method_Declaration.split(" ", 1)
                        self.new_abstract_method_Declaration = parts[0] + " abstract " + parts[1]
                    else:
                        self.new_abstract_method_Declaration = "abstract " + self.old_method_Declaration
                print("Modified declaration:", self.new_abstract_method_Declaration)

    def enterFormalParameter(self, ctx: JavaParserLabeled.FormalParameterContext):
        if self.method_selected:
            self.inputPara = True
            self.oldPara.append(ctx.typeType().getText() + " " + ctx.variableDeclaratorId().getText())
            self.typePara.append(ctx.typeType().getText())

    def enterStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        if self.method_selected:
            self.switch = True
            self.switch_condition = ctx.parExpression().expression()
            if self.switch_condition.methodCall():
                self.method_name = self.switch_condition.methodCall().IDENTIFIER().getText()
                if self.method_name.startswith("get") and len(self.method_name) > 3:
                    field_guess = self.method_name[3:]
                    self.switch_condition = field_guess

    def enterSwitchBlockStatementGroup(self, ctx: JavaParserLabeled.SwitchBlockStatementGroupContext):
        self.body = "{"  # Always reset before starting
        block_statements = ctx.blockStatement()
        if not block_statements:
            return
        start_index = block_statements[0].start.tokenIndex
        stop_index = block_statements[-1].stop.tokenIndex
        # Get the full case body text
        body_text = self.token_stream_rewriter.getText("", start_index, stop_index).strip()
        # Remove trailing "break;" if present
        if body_text.endswith("break;"):
            # Recompute stop index to before the last statement (break)
            stop_index = block_statements[-2].stop.tokenIndex if len(block_statements) > 1 else start_index
            body_text = self.token_stream_rewriter.getText("", start_index, stop_index).strip()
        # Check if the body is *only* a return statement
        # Match things like: "return x;", "return somethingComplicated();" (optionally with spaces)
        import re
        if re.fullmatch(r"return\s+[^;]+;", body_text):
            # Skip storing this case — it's only a return
            print("Skipped body (only return):", body_text)
            return
        # Otherwise, store it
        self.body = body_text
        # print("Body:", self.body)

    def enterSwitchLabel(self, ctx: JavaParserLabeled.SwitchLabelContext):
        if self.method_selected:
            self.switch = True
            if ctx.expression():
                self.switch_label = ctx.constantExpression.getText().split('.')[-1]
            else:
                self.switch_label = "default"
            # self.switch_label = ctx.expression().IDENTIFIER().getText()  # "Movie.REGULAR"
            if self.method_name in self.methods:
                method = self.methods[self.method_name]
                # Construct a new method body with return switch_label
                return_stmt = f"return {ctx.expression().getText()};"
                new_body = "{ " + return_stmt + " }"
                self.old_method_Declaration2 = method + new_body
            if self.method_name in self.methods2:
                y = self.methods2[self.method_name]
                self.new_abstract_method = y + ";"

            switch_label = self.to_pascal_case(self.switch_label)
            self.new_sub_class = ("\n public class " + switch_label
                                  + " extends " + self.switch_condition +
                                  "{\n\t" + self.old_method_Declaration2 +
                                  "\n\t" + self.old_method_Declaration + "\n\t"
                                  )
            # Make body for new subclass
            if self.body and self.body[0] != "{":
                self.body = "{" + self.body
                # Store instead of finalizing
            self.pending_cases.append({"header": self.new_sub_class, "body": self.body})

    def exitStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        if self.method_name in self.class_methods:
            method = self.methods[self.method_name]
            # Construct a new method body with return switch_label
            return_stmt = f"return {self.switch_label};"
            new_body = "{ " + return_stmt + " }"
            self.getter_declaration = method + new_body

    def enterStatement2(self, ctx: JavaParserLabeled.Statement2Context):
        if self.method_selected:
            self.if_else = True
            self.para = ctx.parExpression().expression().getText().split("==")
            self.condition_field = self.para[0]
            self.para[0] = self.para[0][0].upper() + self.para[0][1:]
            constant_name = self.para[1]
            sub_class_name = self.to_pascal_case(constant_name)
            # Define new concrete strategy as subclass of strategy
            pkg_line = ""
            if self.package_name:
                pkg_line = f"package {self.package_name};\n\n"

            condition_field = self.condition_field
            if condition_field in self.private_fields:
                ftype = self.private_fields[condition_field]
                getter_signature = f"\n\tpublic abstract {ftype} get{condition_field.capitalize()}()"
                getter_body = ("{\n"f"\t\treturn {self.class_identifier}.{self.para[1]};\n" "\t}"
                )
                full_getter = getter_signature + getter_body

            new_sub_class = (pkg_line + "\n public class "
                             + sub_class_name
                             + " extends " + self.para[0] + "{\n\t" + " @Override\n\t" +
                             self.old_method_Declaration + "\n\t"
                             )
            body = self.token_stream_rewriter.getText("", ctx.statement(0).block().start.tokenIndex,
                                                      ctx.statement(0).block().stop.tokenIndex)
            # Make body for new subclass
            if body[0] != "{":
                body = "{" + body + "}"
            self.newClasses += new_sub_class + body + full_getter + "\n}"

    def enterStatement10(self, ctx: JavaParserLabeled.StatementContext):
        # Check if this is a return statement
        start = ctx.start.tokenIndex
        stop = ctx.stop.tokenIndex
        return_text = self.token_stream_rewriter.getText("", start, stop)
        if self.current_method:
            # Only keep the expression part (strip "return" and ";")
            expr = return_text
            if hasattr(self, "current_class") and self.class_identifier:
                class_name = self.class_identifier  # e.g., "Employee"
                var_name = class_name[0].lower() + class_name[1:]  # e.g., "employee"
            else:
                var_name = "obj"  # fallback if class not tracked
            # Replace each field reference with var_name.get<Field>()
            for field_name in self.private_fields:
                getter_name = "get" + field_name[0].upper() + field_name[1:]
                expr = re.sub(rf"\b{field_name}\b(?!\s*\.)",
                              f"{var_name}.{getter_name}()",
                              expr)
            # Save the transformed expression
            self.method_returns[self.current_method].append(expr)
        # Pick the last return for use in pending cases
        for method, returns in self.method_returns.items():
            for r in returns:
                self.method_return = r
        # Finalize pending cases
        finalized = ""
        for case in self.pending_cases:
            body = case['body']
            if self.method_return:
                body += "\n\t" + self.method_return
            if not body.endswith("}"):
                body += "}"
            finalized += case['header'] + body + "\n}"

            self.newClasses += finalized
            self.pending_cases.clear()
            print("New subclasses:", self.newClasses)

    def exitClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        if self.enter_method:
            if self.if_else:
                # Create new class(Create an abstract class)
                if "abstract" not in self.old_method_Declaration:
                    # insert after visibility modifier if present, otherwise at the beginning
                    if self.old_method_Declaration.startswith(("public ", "protected ", "private ")):
                        parts = self.old_method_Declaration.split(" ", 1)
                        abstract_method = parts[0] + " abstract " + parts[1]
                    else:
                        abstract_method = "abstract " + self.old_method_Declaration

                getter_method = ""
                # Identify the field used in type checking
                if self.switch:
                    condition_field = self.switch_condition  # from switch
                elif self.if_else:
                    condition_field = self.condition_field  # from if-else
                else:
                    condition_field = None

                if condition_field in self.private_fields:
                    ftype = self.private_fields[condition_field]
                    getter_signature = f"\n\tpublic abstract {ftype} get{condition_field.capitalize()}()"
                else:
                    getter_signature = ""

                pkg_line = ""
                if self.package_name:
                    pkg_line = f"package {self.package_name};\n\n"

                self.abstractClass = pkg_line + "public abstract class " + self.para[0] + getter_signature + ";" + "\n\t" + abstract_method + ";\n}"
                print("Abstract class:")
                print(self.abstractClass)
                # self.new_sub_class
                # self.newClasses = self.newClasses.replace(self.old_method_Declaration, self.new_method_Declaration)
                self.token_stream_rewriter.insertAfter(ctx.start.tokenIndex - 1,
                                                       text="\n" + self.abstractClass + self.newClasses + "\n")
                self.enter_method = False
                self.rewrite_context_class(ctx)

            if self.switch:
                self.abstractClass = ("\npublic abstract class " + self.switch_condition + "{\n\t" + self.new_abstract_method +
                                      "\n\t" + self.new_abstract_method_Declaration + ";\n}")
                print("Abstract class:", self.abstractClass)
                self.newClasses = self.newClasses.replace(self.old_method_Declaration, self.new_method_Declaration)
                self.token_stream_rewriter.insertAfter(ctx.start.tokenIndex - 1,
                                                       text="\n" + self.abstractClass + self.newClasses + "\n")
                self.enter_method = False
        self.enter_class = False

    def to_pascal_case(self, label: str) -> str:
        parts = label.lower().split('_')
        return ''.join(word.capitalize() for word in parts)

    def make_getter(self, field_name, field_type):
        getter_name = "get" + field_name[0].upper() + field_name[1:]
        return f"public abstract {field_type} {getter_name}();"

    def rewrite_context_class(self, ctx: JavaParserLabeled.ClassDeclarationContext):

        P = self.token_stream_rewriter.DEFAULT_PROGRAM_NAME

        # 1. Remove old primitive field
        for cbd in ctx.classBody().classBodyDeclaration():
            member = cbd.memberDeclaration()
            if not member:
                continue

            field_ctx = member.fieldDeclaration()
            if field_ctx:
                var_name = field_ctx.variableDeclarators() \
                    .variableDeclarator(0) \
                    .variableDeclaratorId().getText()

                if var_name == self.condition_field:
                    self.token_stream_rewriter.replace(
                        P,
                        from_idx=field_ctx.start.tokenIndex,
                        to_idx=field_ctx.stop.tokenIndex,
                        text=""
                    )

        # 2. Insert new strategy field
        self.token_stream_rewriter.insertAfter(
            ctx.start.tokenIndex + 1,
            f"\n    private {self.para[0]} type;\n",
            P
        )

        # 3. Rewrite smelly method
        for cbd in ctx.classBody().classBodyDeclaration():
            member = cbd.memberDeclaration()
            if not member:
                continue

            method_ctx = member.methodDeclaration()
            if method_ctx and method_ctx.IDENTIFIER().getText() == self.method_identifier:
                self.token_stream_rewriter.replace(
                    P,
                    from_idx=method_ctx.block().start.tokenIndex,
                    to_idx=method_ctx.block().stop.tokenIndex,
                    text="{\n        type." + self.method_identifier + "();\n    }"
                )

        # 4. Add setter & getter
        self.token_stream_rewriter.insertBefore(
            ctx.stop.tokenIndex - 1,
            f"""
        public void setType({self.para[0]} type) {{
            this.type = type;
        }}

        public {self.para[0]} getType() {{
            return type;
        }}
    """,
            P
        )


def main(args):
    # Step 1: Load input source into stream
    begin_time = time()
    stream = FileStream(args.file, encoding='utf8', errors='ignore')
    # input_stream = StdinStream()
    # Step 2: Create an instance of AssignmentStLexer
    lexer = JavaLexer(stream)
    # Step 3: Convert the input source into a list of tokens
    token_stream = CommonTokenStream(lexer)
    # Step 4: Create an instance of the AssignmentStParser
    parser = JavaParserLabeled(token_stream)
    parser.getTokenStream()
    # Step 5: Create parse tree
    parse_tree = parser.compilationUnit()
    # Step 6: Create an instance of the refactoringListener, and send as a parameter the list of tokens to the class
    my_listener = StrategyPatternRefactoringListener(common_token_stream=token_stream,
                                                     method_identifier='m')
    #                                                     method_identifier='read')
    #                                                     method_identifier='write')

    walker = ParseTreeWalker()
    walker.walk(t=parse_tree, listener=my_listener)
    print('Compiler result:')
    print(my_listener.token_stream_rewriter.getDefaultText())
    with open('C:/Users/98910/Desktop/strategy/ContextIf.refactored.java', mode='w', newline='') as f:
        #    with open('StrategyExample2.refactored.java', mode='w', newline='') as f:
        f.write(my_listener.token_stream_rewriter.getDefaultText())
    end_time = time()
    print("execute time : ", end_time - begin_time)


# Test driver
if __name__ == '__main__':
    argparser = argparse.ArgumentParser()
    argparser.add_argument(
        '-n', '--file',
        help='Input source',
        default=r'C:\Users\98910\Desktop\type_checking_examples_before_refactor\ContextIf.java')
    args_ = argparser.parse_args()
    main(args_)