import sys
from antlr4 import *
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener


class ConditionalStatementsListener(JavaParserLabeledListener):
    def __init__(self):
        self.if_statement = {}
        self.if_conditions = []
        self.switch_condition = []
        self.fields = []
        self.literals = []
        self.switch_label = []

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        field = ctx.variableDeclarators().getText()
        self.fields.append(field)
        print(f"fields in class: {self.fields}")

    def enterBlockStatement1(self, ctx: JavaParserLabeled.BlockStatement1Context):
        text = ctx.getText()
        # print("^^^^", text)

    def enterStatement2(self, ctx: JavaParserLabeled.Statement2Context):
        statement1 = ctx.IF()
        statement2 = ctx.ELSE()
        # condition = ctx.getText()
        condition = ctx.parExpression().expression().getText()  # Extract the condition
        self.if_conditions.append(condition)  # Store the condition in the array
        # print(f"Condition found: {condition}")
        if statement2:
            for condition in self.if_conditions:
                operators = ["==", "!=", "<=", ">="]
                if any(op in condition for op in operators):
                    # Split the condition into left and right-hand sides
                    lhs, rhs = self.split_condition(condition)
                    for field in self.fields:
                        for literal in self.literals:
                            # print("nnn", con)
                            if f"this.{field}" in lhs and literal in rhs:
                                print("Found IF statement involving type field or getter method!")
        #     self.isTypeFieldComparison(condition)
        # for field in self.fields:
        #     if f"this.{field}" in self.if_conditions:
        #         print("Found IF statement involving type field or getter method!")
        # print(".....|", self.if_conditions)
        # if self.isTypeFieldComparison(condition1):
        #     print("Found IF statement involving type field or getter method!")

    def enterParExpression(self, ctx: JavaParserLabeled.ParExpressionContext):
        # self.conditions = ctx.expression().getText()
        x = ctx.expression().getText()
        # print(",,,,1", x)

    def enterExpression14(self, ctx: JavaParserLabeled.Expression14Context):
        exp = ctx.getText()
        self.if_statement = exp
        # print("*1", self.if_statement)

    def enterExpression0(self, ctx: JavaParserLabeled.Expression0Context):
        exp = ctx.getText()
        # print("*2", exp,)

    def enterExpression1(self, ctx: JavaParserLabeled.Expression1Context):
        exp = ctx.getText()
        # print("*3", exp)

    def enterPrimary1(self, ctx: JavaParserLabeled.Primary1Context):
        exp = ctx.getText()
        # print("*4", exp)

    # Literals in Java is a synthetic representation of boolean, numeric, character, or string data
    def enterPrimary3(self, ctx: JavaParserLabeled.Primary3Context):
        exp = ctx.getText()
        self.literals.append(exp)
        # print("*5", exp)

    # def enterLiteral0(self, ctx:JavaParserLabeled.Literal0Context):
    #     c = ctx.integerLiteral().getText()
    #     self.literals.append(c)
    #
    # def enterLiteral4(self, ctx:JavaParserLabeled.Literal4Context):
    #     d = ctx.integerLiteral().getText()
    #     self.const.append(d)

    def enterStatement8(self, ctx: JavaParserLabeled.Statement8Context):
        statement = ctx.SWITCH()
        if statement:
            condition = ctx.parExpression().getText()
            self.switch_condition.append(condition)  # Store the condition in the array
            # for field in self.fields:
            #     for literal in self.literals:
            #         # unicode_values = [ord(char) for char in f"case{literal}:"]
            #         # print(".....u", unicode_values)
            #         # print("................", f"case{literal}:")
            #         if f"(this.{field})" in self.switch_condition and f"case{literal}:" in self.switch_label:
            #             print("Found Switch statement involving type field or getter method!")
            #print(f"Condition found: {condition}")
            #print("All switch conditions:", self.switch_condition)

    def enterSwitchLabel(self, ctx: JavaParserLabeled.SwitchLabelContext):
        label = ctx.getText()
        #print(".........", label)
        self.switch_label.append(label)
        for field in self.fields:
            for literal in self.literals:
                # unicode_values = [ord(char) for char in f"case{literal}:"]
                # print(".....u", unicode_values)
                # print("................", f"case{literal}:")
                if f"(this.{field})" in self.switch_condition and f"case{literal}:" in self.switch_label:
                    print("Found Switch statement involving type field or getter method!")
        # for label in self.switch_label:
        #     unicode_values = [ord(char) for char in label]
        #     print("....l", unicode_values)

        # Handle 'if' statements
        # condition = ctx.parExpression().expression()
        # print(".....", condition)
        # print(f"IF Statement condition: {condition.getText()}")
        # if self.isTypeFieldComparison(condition):
        #     print("Found IF statement involving type field or getter method!")

    # # def enterSwitchStatement(self, ctx: JavaParserLabeled.SwitchStatementContext):
    # #     print(f"Switch statement with condition: {ctx.parExpression().getText()}")
    # #     for label in ctx.switchBlockStatementGroup():
    # #         for switch_label in label.switchLabel():
    # #             case_expr = switch_label.constantExpression() if switch_label.constantExpression() else None
    # #             if case_expr and self.isTypeFieldComparison(case_expr):
    # #                 print(f"Found SWITCH case involving type field or getter method: {case_expr.getText()}")
    #
    def isTypeFieldComparison(self, expression):
        operators = ["==", "!="]
        if any(op in expression for op in operators):
            # Split the condition into left and right-hand sides
            lhs, rhs = self.split_condition(expression)
            # print("666", lhs, ',',  rhs)
            # for field in self.fields:
            #     if f"(this.{field}" in self.if_conditions:
            # Check if one side is a class state attribute or getter
            is_lhs_state = self.is_state_attribute(lhs)
            is_rhs_state = self.is_state_attribute(rhs)

            # Check if the other side is a static attribute or constant
            is_lhs_static = self.is_static_attribute(lhs)
            is_rhs_static = self.is_static_attribute(rhs)

            # Return True if valid comparison is detected
            return (is_lhs_state and is_rhs_static) or (is_rhs_state and is_lhs_static)

        return False
        # This function detects if the expression compares with the type field or a getter method.
        # Check if the expression contains a field or getter method like 'type' or 'getType()'
        # text = expression.lower()
        # if 'type' in text or 'gettype' in text:
        #     return True
        # return False

    def split_condition(self, condition: str) -> tuple:
        """
        Split the condition into left-hand side (lhs) and right-hand side (rhs).
        """
        for op in ["==", "!="]:
            if op in condition:
                return condition.split(op)
        return "", ""

    def is_state_attribute(self, expr: str) -> bool:
        """
        Check if the expression refers to a state attribute or its getter.
        """
        state_keywords = ["this.type", "getType()"]
        return any(keyword in expr for keyword in state_keywords)

    def is_static_attribute(self, expr: str) -> bool:
        """
        Check if the expression refers to a static attribute or constant.
        """
        # Example logic for detecting static attributes/constants
        return expr.isupper() or expr.isdigit()


def parse_java_code(java_code):
    input_stream = InputStream(java_code)
    lexer = JavaLexer(input_stream)
    token_stream = CommonTokenStream(lexer)
    parser = JavaParserLabeled(token_stream)

    # Start parsing from the 'compilationUnit' rule
    tree = parser.compilationUnit()

    # Create a custom listener to detect specific patterns
    listener = ConditionalStatementsListener()
    print("Starting parse tree walk...")
    walker = ParseTreeWalker()
    walker.walk(listener, tree)
    print("Finished parse tree walk.")


if __name__ == '__main__':
    # Example Java code to test
    java_code = """
    public class Test {
        private int type;

        public int getType() {
            return type;
        }

        public void testMethod() {
            if (this.type == 1) {
                System.out.println("Type is 1");
            }
            else if (this.type == 2) {
                System.out.println("Type is 2");
            }
            else {
                System.out.println("Type is 3");
            }

            switch (this.type) {
                case 1:
                    System.out.println("Type is 1 in switch");
                    break;
                case 2:
                    System.out.println("Type is 2 in switch");
                    break;
                default:
                    System.out.println("Default case");
            }
        }
    }
    """

    parse_java_code(java_code)
