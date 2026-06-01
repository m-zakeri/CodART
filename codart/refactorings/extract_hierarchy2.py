import os
import sys
import argparse
from time import time
from antlr4 import *
from antlr4.TokenStreamRewriter import TokenStreamRewriter
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener


class ConditionalStatementsListener(JavaParserLabeledListener):
    def __init__(self):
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

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.enter_class = True
        self.class_identifier = ctx.IDENTIFIER().getText()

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
        self.enter_method = True
        self.method_identifier = ctx.IDENTIFIER().getText()
        parameters = ctx.formalParameters().getText()
        return_type = ctx.typeTypeOrVoid().getText()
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


class StrategyPatternRefactoringListener(JavaParserLabeledListener):
    """
    Implementing State/Strategy pattern to refactor type checking
    """

    def __init__(self, common_token_stream: CommonTokenStream = None, method_identifier: str = None):
        """
        :param common_token_stream:
        """
        self.i = 0
        self.enter_method = False
        self.token_stream = common_token_stream
        self.method_identifier = method_identifier
        self.class_identifier = ""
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
        self.old_method_Declaration = ""
        self.new_method_Declaration = ""
        self.body = ""
        # Move all the tokens in the source code in a buffer, token_stream_rewriter.
        if common_token_stream is not None:
            self.token_stream_rewriter = TokenStreamRewriter(common_token_stream)
        else:
            raise TypeError('common_token_stream is None')

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.enter_class = True
        self.class_identifier = ctx.IDENTIFIER().getText()

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        grand_parent_ctx = ctx.parentCtx.parentCtx
        self.method_selected = False
        # print("*****", ctx.IDENTIFIER().getText())
        if ctx.IDENTIFIER().getText() == self.method_identifier:
            self.enter_method = True
            self.method_selected = True
            self.old_method_Declaration = self.token_stream_rewriter.getText("",
                                                                             grand_parent_ctx.modifier(
                                                                                 0).start.tokenIndex,
                                                                             ctx.formalParameters().stop.tokenIndex)
            # self.old_method_Declaration = self.old_method_Declaration.replace(self.method_identifier, "doOperation")
            # print("......", self.old_method_Declaration)

    def enterStatement2(self, ctx: JavaParserLabeled.Statement2Context):
        if self.method_selected:
            self.if_else = True
            self.para = ctx.parExpression().expression().getText().split("==")
            self.para[0] = self.para[0][0].upper() + self.para[0][1:]
            # print("-----", self.para)
            # Define new concrete strategy as subclass of strategy
            new_sub_class = ("\n public class SubClass"
                             + str(self.currentClass)
                             + " extends " + self.para[0] + "{\n\t" + self.old_method_Declaration + "\n\t"
                             )
            print("vv", new_sub_class)
            # body = self.token_stream_rewriter.getText("", ctx.statement(0).block().start.tokenIndex,
            #                                           ctx.statement(0).block().stop.tokenIndex)
            # body = self.token_stream_rewriter.getText("", ctx.statement(0).start.tokenIndex,
            #                                           ctx.statement(0).stop.tokenIndex)
            # print("^^^^^^", body)

            # Make body for new subclass
            # if body[0] != "{":
            #     body = "{" + body + "}"
            # self.newClasses += new_sub_class + body + "\n}"
            # # print("####", self.newClasses)
            # self.currentClass += 1

    def enterStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        if self.method_selected:
            self.switch = True
            self.switch_condition = ctx.parExpression().expression().getText()
            print("^^^^^^", ctx.switchBlockStatementGroup())
            # Define new concrete strategy as subclass of strategy
            # new_sub_class = ("\n public class"
            #                  + str(self.currentClass)
            #                  + " extends " + self.para[0] + "{\n\t" + self.old_method_Declaration + "\n\t"
            #                  )
            # self.body = self.token_stream_rewriter.getText(ctx.switchBlockStatementGroup.start())

            # Define new concrete strategy as subclass of strategy

            # print("vv", new_sub_class)

    def enterSwitchBlockStatementGroup(self, ctx: JavaParserLabeled.SwitchBlockStatementGroupContext):
        print("^^^^^^", ctx.blockStatement())
        # print("^^^^^^", self.body)

        # Make body for new subclass
        # if body[0] != "{":
        #     body = "{" + body + "}"

    def enterSwitchLabel(self, ctx: JavaParserLabeled.SwitchLabelContext):
        if self.method_selected:
            self.switch = True
            self.switch_label = ctx.expression().getText()
            new_sub_class = ("\n public class " + self.switch_label
                             + " extends " + self.switch_condition + "{\n\t" + self.old_method_Declaration + "\n\t"
                             )
            self.newClasses += new_sub_class + self.body + "\n}"
            print("####", self.newClasses)





    def exitClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        if self.enter_method:
            # print("@@@@@", self.ifelse, self.inputPara)
            if self.if_else and self.inputPara:
                # Create new class(Create an abstract class)
                self.abstractClass = "\npublic abstract class " + self.para[0] + "{\n\t" + self.new_method_Declaration + ";\n}"
                # print("@@@@@", self.interface)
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


# def parse_java_code(java_code, args):
#     input_stream = InputStream(java_code)
#     lexer = JavaLexer(input_stream)
#     token_stream = CommonTokenStream(lexer)
#     parser = JavaParserLabeled(token_stream)
#
#     # Start parsing from the 'compilationUnit' rule
#     tree = parser.compilationUnit()
#
#     # Create a custom listener to detect specific patterns
#     listener = ConditionalStatementsListener()
#     print("Starting parse tree walk...")
#     walker = ParseTreeWalker()
#     walker.walk(listener, tree)
#     print("Finished parse tree walk.")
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
#     my_listener = StrategyPatternRefactoringListener(common_token_stream=token_stream,
#                                                      method_identifier='m')
#     #                                                     method_identifier='read')
#     #                                                     method_identifier='write')
#
#     walker = ParseTreeWalker()
#     walker.walk(t=parse_tree, listener=my_listener)
#
#     print('Compiler result:')
#     print(my_listener.token_stream_rewriter.getDefaultText())
#
#     with open('C:/Users/98910/Desktop/type_checking/example1_switch_refactored.java', mode='w', newline='') as f:
#         #    with open('StrategyExample1.refactored.java', mode='w', newline='') as f:
#         #    with open('StrategyExample2.refactored.java', mode='w', newline='') as f:
#         f.write(my_listener.token_stream_rewriter.getDefaultText())
#
#     end_time = time()
#     print("execute time : ", end_time - begin_time)
#
#
# if __name__ == '__main__':
#     # Example Java code to test
#     java_code = """
# import java.util.ArrayList;
#
# public class Client {
#
# 	public void initiateCalls(ArrayList<Telephone> list) {
# 		for(Telephone phone : list) {
# 			if(phone.getPhoneType() == PhoneType.POTSPHONE) {
# 				PotsPhone pp = (PotsPhone)phone;
# 				pp.turnManivelle();
# 				pp.call();
# 			} else if(phone.getPhoneType() == PhoneType.ISDNPHONE) {
# 				IsdnPhone ip = (IsdnPhone)phone;
# 				ip.initializeLine();
# 				ip.makeConnection();
# 			} else if(phone.getPhoneType() == PhoneType.OPERATORPHONE) {
# 				OperatorPhone op = (OperatorPhone)phone;
# 				op.operatorMode(true);
# 				op.call();
# 			}
# 		}
# 	}
# }
#
#     """
#
#     # parse_java_code(java_code)
#
#     argparser = argparse.ArgumentParser()
#     argparser.add_argument(
#         '-n', '--file',
#         help='Input source', default=r'C:\Users\98910\Desktop\all_example_for_type_checking\Telephone_Call\Telephone_Call\Client.java')
#     #        help = 'Input source', default = r'StrategyExample1.java')
#     #        help = 'Input source', default = r'StrategyExample2.java')
#     args_ = argparser.parse_args()
#     parse_java_code(java_code, args_)

def get_all_java_files(directory):
    java_files = []
    for root, _, files in os.walk(directory):
        for file in files:
            if file.endswith(".java"):
                java_files.append(os.path.join(root, file))
    return java_files


def parse_java_file(file_path, listener_class):
    input_stream = FileStream(file_path, encoding="utf-8")
    lexer = JavaLexer(input_stream)
    stream = CommonTokenStream(lexer)
    parser = JavaParserLabeled(stream)
    tree = parser.compilationUnit()
    listener = listener_class()
    walker = ParseTreeWalker()
    walker.walk(listener, tree)


def main(args):
    # Hardcoded path to the directory containing Java files
    path_to_java_files = "C:/Users/98910/Desktop/all_example_for_type_checking/Employee_Payment/Employee_Payment"

    java_files = get_all_java_files(path_to_java_files)
    if not java_files:
        print("No Java files found in the provided directory.")
        return

    for java_file in java_files:
        print(f"\nParsing {java_file}")
        try:
            parse_java_file(java_file, ConditionalStatementsListener)  # or StrategyPatternRefactoringListener
        except Exception as e:
            print(f"Error parsing {java_file}: {e}")

        # Step 1: Load input source into stream
        begin_time = time()
        stream = FileStream(args.file, encoding='utf8', errors='ignore')
        # input_stream = StdinStream()
        print('Input stream:')
        print(stream)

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



if __name__ == "__main__":
    argparser = argparse.ArgumentParser()
    argparser.add_argument(
        '-n', '--file',
        help='Input source', default=r'C:\Users\98910\Desktop\all_example_for_type_checking\article_example\1\ContextIfStatment.java')
    #        help = 'Input source', default = r'StrategyExample1.java')
    #        help = 'Input source', default = r'StrategyExample2.java')
    args_ = argparser.parse_args()
    main(args_)


