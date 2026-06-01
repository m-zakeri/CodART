import argparse
import re
from collections import defaultdict
from time import time

from antlr4 import *
from antlr4.TokenStreamRewriter import TokenStreamRewriter

from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener
from codart.refactorings.encapsulate_field import main as encapsulate_field


class StrategyPatternRefactoringListener(JavaParserLabeledListener):
    """
    Implementing State/Strategy pattern to refactor type checking
    """

    def __init__(self, common_token_stream: CommonTokenStream = None, method_identifier: str = None):
        """
        :param common_token_stream:
        """
        self.methods = {}
        self.methods2 = {}
        self.i = 0
        self.enter_method = False
        self.token_stream = common_token_stream
        self.method_identifier = method_identifier
        self.class_identifier = ""
        self.method_identifie = ""
        self.currentClass = 1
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
        self.new_method_Declaration = ""
        self.new_method_Declaration_ = ""
        self.old_method_Declaration2 = ""
        self.new_abstract_method_Declaration = ""
        self.method = ""
        self.getter_Declaration = []
        self.body = ""
        self.new_sub_class = ""
        self.class_fields = set()
        self.getters = {}
        self.filtered_methods = ""
        self.method_name = ""
        self.current_method = None
        self.method_returns = {}
        self.method_return = ""
        self.pending_cases = []
        self.local_vars = []
        self.new_abstract_method = ""
        self.private_fields = {}
        self.current_method = None
        self.method_returns = defaultdict(list)
        self.method_return = None
        self.pending_cases = []
        self.current_class = ""
        # Move all the tokens in the source code in a buffer, token_stream_rewriter.
        if common_token_stream is not None:
            self.token_stream_rewriter = TokenStreamRewriter(common_token_stream)
        else:
            raise TypeError('common_token_stream is None')

        self.private_fields = {}

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.enter_class = True
        self.class_identifier = ctx.IDENTIFIER().getText()
        self.current_class = ctx.IDENTIFIER().getText()

    def get_modifiers(self, ctx):
        p = ctx.parentCtx
        while p:
            if hasattr(p, "modifier"):
                return [m.getText() for m in p.modifier()]
            p = p.parentCtx
        return []

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        modifiers = self.get_modifiers(ctx)
        field_type = ctx.typeType().getText()
        if "private" in modifiers:
            for var in ctx.variableDeclarators().variableDeclarator():
                field_name = var.variableDeclaratorId().getText()
                self.private_fields[field_name] = field_type

        # field = ctx.variableDeclarators().variableDeclaratorId().var.getText()
        # self.fields.append(field)
        # Save class field names
        for declarator in ctx.variableDeclarators().variableDeclarator():
            field_name = declarator.variableDeclaratorId().getText()
            self.class_fields.add(field_name)

        #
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
            # Debug
            print(f"Collected private field: {field_name} ({field_type})")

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

    def enterStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        if self.method_selected:
            self.switch = True
            self.switch_condition = ctx.parExpression().expression()
            if self.switch_condition.methodCall():
                self.method_name = self.switch_condition.methodCall().IDENTIFIER().getText()
                # print("xxxx", self.method_name)
                if self.method_name.startswith("get") and len(self.method_name) > 3:
                    field_guess = self.method_name[3:]
                    self.switch_condition = field_guess

            # print("^^^^^^", ctx.switchBlockStatementGroup())
            # # Define new concrete strategy as subclass of strategy
            # new_sub_class = ("\n public class"
            #                  + str(self.currentClass)
            #                  + " extends " + "x" + "{\n\t" + self.old_method_Declaration + "\n\t"
            #                  )
            # self.body = self.token_stream_rewriter.getText(ctx.switchBlockStatementGroup.start())

            # Define new concrete strategy as subclass of strategy

            # print("vv", new_sub_class)

    def exitStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        if self.method_name in self.methods:
            # print("zzz", self.methods[self.method_name])
            x = self.methods[self.method_name]
            # Construct a new method body with return switch_label
            return_stmt = f"return {self.switch_label};"
            new_body = "{ " + return_stmt + " }"
            self.old_method_Declaration2 = x + new_body

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        self.current_method = ctx.IDENTIFIER().getText()
        grand_parent_ctx = ctx.parentCtx.parentCtx
        # self.enter_method = True
        # self.method_identifier = ctx.IDENTIFIER().getText()
        # parameters = ctx.formalParameters().getText()
        # return_type = ctx.typeTypeOrVoid().getText()
        # if parameters != "()" or return_type == "void":
        #     return
        #
        # if self.method_identifier.startswith("get") or self.method_identifier.startswith("is"):
        #     method_body = ctx.methodBody().getText()
        #
        #     for field in self.class_fields:
        #         if f"return{field}" in method_body or f"return this.{field}" in method_body:
        #             self.getters[self.method_identifier] = field
        #             print(".", self.method_identifier, ".", self.switch_condition)
        #             if self.method_identifier == self.method_name:
        #                 self.getter_Declaration = "{" + self.token_stream_rewriter.getText("",
        #                                                                          grand_parent_ctx.modifier(
        #                                                                              0).start.tokenIndex,
        #                                                                          ctx.formalParameters().stop.tokenIndex) + "}"
        #
        #             print("getter", self.getter_Declaration)
        ###############
        self.method_selected = False
        # print("*****", ctx.IDENTIFIER().getText())
        self.method = ctx.IDENTIFIER().getText()
        if ctx.IDENTIFIER().getText() == self.method_identifier:
            self.current_method = ctx.IDENTIFIER().getText()
            self.method_returns[self.current_method] = []
            self.local_vars = []
            self.enter_method = True
            self.method_selected = True
            self.old_method_Declaration = self.token_stream_rewriter.getText("",
                                                                             grand_parent_ctx.modifier(
                                                                                 0).start.tokenIndex,
                                                                             ctx.formalParameters().stop.tokenIndex)

            print("ll", self.old_method_Declaration)

        method_name2 = ctx.IDENTIFIER().getText()
        method_decl = self.token_stream_rewriter.getText("",
                                                         grand_parent_ctx.modifier(0).start.tokenIndex,
                                                         ctx.formalParameters().stop.tokenIndex)
        self.methods[method_name2] = method_decl

        method_name3 = ctx.IDENTIFIER().getText()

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

        # # Append a semicolon after the parameters (instead of keeping the body)
        # self.token_stream_rewriter.insertAfter(
        #     index=ctx.formalParameters().stop.tokenIndex,
        #     text=";"
        # )

        # Get the modified method declaration text
        method_decl_with_abstract = self.token_stream_rewriter.getText(
            program_name=self.token_stream_rewriter.DEFAULT_PROGRAM_NAME,
            start=start_index,
            stop=stop_index
        )

        # Save the modified version
        self.methods2[method_name3] = method_decl_with_abstract
        # print("ii", self.methods2 )

    def enterStatement2(self, ctx: JavaParserLabeled.Statement2Context):
        if self.method_selected:
            self.if_else = True
            self.para = ctx.parExpression().expression().getText().split("==")
            print("ddd", self.para[0])
            # if self.para[0] in self.private_fields:
            #     dir = "C:/Users/98910/Desktop/all_example_for_type_checking/article_example/1"
            #     s = self.para[0]
            #     en = encapsulate_field(dir, "com.org", "ContextIfStatment", s)
            self.para[0] = self.para[0][0].upper() + self.para[0][1:]

            constant_name = self.para[1]
            sub_class_name = self.constant_to_class_name(constant_name)
            print(sub_class_name)
            # Define new concrete strategy as subclass of strategy
            new_sub_class = ("\n public class "
                             + sub_class_name
                             + " extends " + self.para[0] + "{\n\t" + self.old_method_Declaration + "\n\t"
                             )
            # print("vv", new_sub_class)

            body = self.token_stream_rewriter.getText("", ctx.statement(0).block().start.tokenIndex,
                                                      ctx.statement(0).block().stop.tokenIndex)
            # print("^^^^^^", body)

            # Make body for new subclass
            if body[0] != "{":
                body = "{" + body + "}"
            self.newClasses += new_sub_class + body + "\n}"
            print("####", self.newClasses)
            self.currentClass += 1

    def enterSwitchBlockStatementGroup(self, ctx: JavaParserLabeled.SwitchBlockStatementGroupContext):
        # block_statements = ctx.blockStatement()
        # if not block_statements:
        #     return
        #
        # # Assume we use all statements at first
        # start_index = block_statements[0].start.tokenIndex
        # stop_index = block_statements[-1].stop.tokenIndex
        #
        # # Check last block statement text
        # last_stmt_text = self.token_stream_rewriter.getText(
        #     "",
        #     block_statements[-1].start.tokenIndex,
        #     block_statements[-1].stop.tokenIndex
        # ).strip()
        #
        # if last_stmt_text == "break;":  # If the last statement is exactly 'break;'
        #     # Move stop index to end of second last block statement
        #     stop_index = block_statements[-2].stop.tokenIndex if len(block_statements) > 1 else start_index
        #
        # # Get body without trailing break
        # self.body = self.token_stream_rewriter.getText("", start_index, stop_index)
        #
        # print("Body:", self.body)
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

        # ✅ Check if the body is *only* a return statement
        # Match things like: "return x;", "return somethingComplicated();" (optionally with spaces)
        import re
        if re.fullmatch(r"return\s+[^;]+;", body_text):
            # Skip storing this case — it's only a return
            print("Skipped body (only return):", body_text)
            return

        # Otherwise, store it
        self.body = body_text
        print("Body:", self.body)

    def enterSwitchLabel(self, ctx: JavaParserLabeled.SwitchLabelContext):
        if self.method_selected:
            self.switch = True
            if ctx.expression():
                self.switch_label = ctx.constantExpression.getText().split('.')[-1]
            else:
                self.switch_label = "default"
            # self.switch_label = ctx.expression().IDENTIFIER().getText()  # "Movie.REGULAR"
            if self.method_name in self.methods:
                # print("zzz", self.methods[self.method_name])
                x = self.methods[self.method_name]
                # Construct a new method body with return switch_label
                return_stmt = f"return {ctx.expression().getText()};"
                new_body = "{ " + return_stmt + " }"
                self.old_method_Declaration2 = x + new_body

            if self.method_name in self.methods2:
                y = self.methods2[self.method_name]
                self.new_abstract_method = y + ";"
                # print("nn", self.new_abstract_method)

            self.switch_label = self.to_pascal_case(self.switch_label)
            self.new_sub_class = ("\n public class " + self.switch_label
                                  + " extends " + self.switch_condition + "{\n\t" + self.old_method_Declaration2 + "\n\t" + self.old_method_Declaration + "\n\t"
                                  )
            # Make body for new subclass
            if self.body and self.body[0] != "{":
                self.body = "{" + self.body
                print("hhh", self.body)
                # Store instead of finalizing
            self.pending_cases.append({"header": self.new_sub_class, "body": self.body})

            self.currentClass += 1
            # self.newClasses += self.new_sub_class + self.body + "\n}"
            # print("New subclasses:", self.newClasses)
            # self.currentClass += 1

    def to_pascal_case(self, label: str) -> str:
        parts = label.lower().split('_')
        return ''.join(word.capitalize() for word in parts)

    def enterStatement10(self, ctx: JavaParserLabeled.StatementContext):
        # Check if this is a return statement
        start = ctx.start.tokenIndex
        stop = ctx.stop.tokenIndex
        return_text = self.token_stream_rewriter.getText("", start, stop)
        # print("lll", return_text)
        if self.current_method:
            # Only keep the expression part (strip "return" and ";")
            # expr = return_text.replace("return", "").replace(";", "").strip()
            expr = return_text

            # # Replace *every* private field inside the expression
            # for field_name in self.private_fields:
            #     getter_name = "get" + field_name[0].upper() + field_name[1:]
            #     # Replace occurrences of the field with its getter
            #     expr = re.sub(rf"\b{field_name}\b", getter_name + "()", expr)
            # 👇 dynamically infer variable name based on current class
            if hasattr(self, "current_class") and self.current_class:
                class_name = self.current_class  # e.g., "Employee"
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
            # if self.current_method:
            #     self.method_returns[self.current_method].append(return_text)
            # for method, returns in self.method_returns.items():
            #     for r in returns:
            #         self.method_return = r
            # # self.newClasses += self.new_sub_class + self.body + "\n\t" + self.method_return + "}" + "\n}"
            # # print("New subclasses:", self.newClasses)
            #         # Now finalize all pending cases
            #     finalized = ""
            #     for case in self.pending_cases:
            #         body = case['body']
            #         if self.method_return:
            #             body += "\n\t" + self.method_return
            #         if not body.endswith("}"):
            #             body += "}"
            #         finalized += case['header'] + body + "\n}"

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
                self.abstractClass = "\npublic abstract class " + self.para[0] + "{\n\t" + abstract_method + ";\n}"
                print("Abstract class:", self.abstractClass)
                self.newClasses = self.newClasses.replace(self.old_method_Declaration, self.new_method_Declaration)
                self.token_stream_rewriter.insertAfter(ctx.start.tokenIndex - 1,
                                                       text="\n" + self.abstractClass + self.newClasses + "\n")
                self.enter_method = False

            print("@@@@@", self.if_else, self.inputPara)
            if self.if_else and self.inputPara:
                # Create new class(Create an abstract class)
                # self.abstractClass = "\npublic abstract class " + self.para[0] + "{\n\t" + self.new_method_Declaration + ";\n}"
                # print("@@@@@", self.interface)
                self.abstractClass = "\npublic abstract class " + self.switch_condition + "{\n\t" + self.new_abstract_method + "\n\t" + self.new_abstract_method_Declaration + ";\n}"
                print("Abstract class:", self.abstractClass)
                self.newClasses = self.newClasses.replace(self.old_method_Declaration, self.new_method_Declaration)
                self.token_stream_rewriter.insertAfter(ctx.start.tokenIndex - 1,
                                                       text="\n" + self.abstractClass + self.newClasses + "\n")
                self.enter_method = False
        self.enter_class = False

    def enterFormalParameter(self, ctx: JavaParserLabeled.FormalParameterContext):
        if self.method_selected:
            self.inputPara = True
            self.oldPara.append(ctx.typeType().getText() + " " + ctx.variableDeclaratorId().getText())
            self.typePara.append(ctx.typeType().getText())

    def exitMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        # self.newClasses += self.new_sub_class + self.body + "\n\t\t" + self.method_return + "}" + "\n}"
        # print("New subclasses:", self.newClasses)
        self.current_method = None
        if self.method_selected:
            # Make new method declaration
            if self.if_else and self.inputPara:
                self.newPara = []
                for item in self.oldPara:
                    if not item.endswith(str(self.para[0])):
                        self.newPara.append(item)
                self.newPara = ', '.join(self.newPara)
                LPRANindex = self.old_method_Declaration.index('(')
                self.new_method_Declaration = self.old_method_Declaration[:LPRANindex] + "(" + self.newPara + ")"
                new_name = self.old_method_Declaration.replace("doOperation", self.method_identifier + "Strategy")
                temp1 = ', '.join(self.oldPara)
                temp1 = "(" + temp1 + ")"
                temp2 = "(" + self.newPara + ")"
                new_name = new_name.replace(temp1, temp2)
                for item in self.typePara:
                    self.newPara = self.newPara.replace(item, "")
                # Modify original class
                newbody = (
                        " private MyStrategy strategy;\n"
                        + "\tpublic "
                        + self.class_identifier
                        + "(MyStrategy strategy){\n"
                        + "\t\tthis.strategy = strategy;\n"
                        + "\t}\n" + "\t" + new_name + "{\n"
                        + "\t\treturn" + " get" + self.para[0] + "("
                        + self.newPara + ");\n"
                        + "\t}"
                )

                self.token_stream_rewriter.replaceRange(
                    ctx.parentCtx.parentCtx.start.tokenIndex,
                    ctx.stop.tokenIndex,
                    newbody,
                )

    def constant_to_class_name(self, constant_name: str) -> str:
        parts = constant_name.lower().split("_")
        return "".join(part.capitalize() for part in parts)


def main(args):
    # Step 1: Load input source into stream
    begin_time = time()
    stream = FileStream(args.file, encoding='utf8', errors='ignore')
    # input_stream = StdinStream()
    # print('Input stream:')
    # print(stream)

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
                                                     method_identifier='getCharge')
    #                                                     method_identifier='read')
    #                                                     method_identifier='write')

    walker = ParseTreeWalker()
    walker.walk(t=parse_tree, listener=my_listener)

    print('Compiler result:')
    print(my_listener.token_stream_rewriter.getDefaultText())

    with open('C:/Users/98910/Desktop/strategy/1.refactored.java', mode='w', newline='') as f:
        #    with open('StrategyExample1.refactored.java', mode='w', newline='') as f:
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
        default=r'C:\Users\98910\Desktop\all_example_for_type_checking\Video_Store_7\Video_Store_7\Movie.java')
    #        help = 'Input source', default = r'StrategyExample1.java')
    #        help = 'Input source', default = r'StrategyExample2.java')
    args_ = argparser.parse_args()
    main(args_)