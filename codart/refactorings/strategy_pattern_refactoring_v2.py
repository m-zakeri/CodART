import argparse
import re
from collections import defaultdict
from time import time

from antlr4 import *
from antlr4.TokenStreamRewriter import TokenStreamRewriter

from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener


# ================= SYMBOL TABLE =================
class SymbolTable:
    """
    Tracks which methods use which instance fields.
    """
    def __init__(self):
        # Map: { class_name: { method_name: set(fields_used) } }
        self.usage = defaultdict(lambda: defaultdict(set))

    def add_field_usage(self, class_name: str, method_name: str, field_name: str):
        self.usage[class_name][method_name].add(field_name)

    def uses_instance_fields(self, class_name: str, method_name: str) -> bool:
        return len(self.usage[class_name][method_name]) > 0


# ================= FIELD USAGE LISTENER =================
# ---------------- FIELD USAGE LISTENER ----------------
class FieldUsageListener(JavaParserLabeledListener):
    """
    First pass: detect which methods use which private fields
    """
    def __init__(self):
        super().__init__()
        self.symbol_table = None  # assign externally
        self.current_class = None
        self.current_method = None
        self.private_fields = set()

    def enterClassDeclaration(self, ctx: JavaParserLabeled.ClassDeclarationContext):
        self.current_class = ctx.IDENTIFIER().getText()
        self.private_fields.clear()

    def enterFieldDeclaration(self, ctx: JavaParserLabeled.FieldDeclarationContext):
        class_body_decl = ctx.parentCtx.parentCtx
        modifiers = [m.getText() for m in getattr(class_body_decl, "modifier", [])]
        if "private" in modifiers:
            for declarator in ctx.variableDeclarators().variableDeclarator():
                field_name = declarator.variableDeclaratorId().getText()
                self.private_fields.add(field_name)

    def enterMethodDeclaration(self, ctx: JavaParserLabeled.MethodDeclarationContext):
        self.current_method = ctx.IDENTIFIER().getText()

    def enterExpression0(self, ctx: JavaParserLabeled.Expression0Context):
        if not self.current_method or not self.private_fields:
            return
        text = ctx.getText()
        for field in self.private_fields:
            if field in text:
                if self.symbol_table:
                    self.symbol_table.add_field_usage(
                        self.current_class,
                        self.current_method,
                        field
                    )



# ================= STRATEGY PATTERN REFRACTOR =================
class StrategyPatternRefactoringListenerForSwitch(JavaParserLabeledListener):
    """
    Implements Strategy/State refactoring. Uses symbol table to determine
    if a method uses instance fields.
    """

    def __init__(self, common_token_stream: CommonTokenStream, method_identifier: str, symbol_table: SymbolTable):
        self.symbol_table = symbol_table
        self.token_stream_rewriter = TokenStreamRewriter(common_token_stream)
        self.method_identifier = method_identifier

        self.current_class = ""
        self.current_method = None
        self.method_selected = False
        self.enter_method = False
        self.local_vars = []
        self.private_fields = {}
        self.old_method_Declaration = ""
        self.modified_old_method_Declaration = ""
        self.new_abstract_method_declaration = ""
        self.methods = {}
        self.modified_methods = {}
        self.uses_instance_fields = False
        self.params_injected = False

        # Switch/Case handling
        self.switch = False
        self.switch_condition = ""
        self.switch_label = ""
        self.method_name = ""
        self.new_sub_class = ""
        self.body = ""
        self.pending_cases = []
        self.case_has_return = False
        self.final_method_return = None
        self.newClasses = ""
        self.abstractClass = ""
        self.new_abstract_method = ""

    # ---------------- CLASS ----------------
    def enterClassDeclaration(self, ctx):
        self.current_class = ctx.IDENTIFIER().getText()
        self.enter_method = False
        self.method_selected = False

    def exitClassDeclaration(self, ctx):
        if self.method_selected and self.switch:
            for case in self.pending_cases:
                body = case["body"]
                if not case.get("case_has_return", False) and getattr(self, "final_method_return", None):
                    body = body.rstrip("}") + f"\t\t{self.final_method_return}\n}}"
                self.newClasses += case["header"] + body + "\n}"
            self.pending_cases.clear()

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

    # ---------------- FIELD DECLARATION ----------------
    def enterFieldDeclaration(self, ctx):
        class_body_decl = ctx.parentCtx.parentCtx
        modifiers = [m.getText() for m in getattr(class_body_decl, "modifier", [])]
        if "private" in modifiers:
            for declarator in ctx.variableDeclarators().variableDeclarator():
                field_name = declarator.variableDeclaratorId().getText()
                self.private_fields[field_name] = ctx.typeType().getText()

    # ---------------- METHOD ----------------
    def enterMethodDeclaration(self, ctx):
        grand_parent_ctx = ctx.parentCtx.parentCtx
        method_name = ctx.IDENTIFIER().getText()
        self.current_method = method_name
        self.method_selected = (method_name == self.method_identifier)
        self.enter_method = True if self.method_selected else False
        self.local_vars.clear()
        self.params_injected = False

        self.uses_instance_fields = self.symbol_table.uses_instance_fields(
            self.current_class,
            self.current_method
        )

        # Save old method declaration
        if self.method_selected:
            self.old_method_Declaration = self.token_stream_rewriter.getText(
                "",
                grand_parent_ctx.modifier(0).start.tokenIndex,
                ctx.formalParameters().stop.tokenIndex
            )
            print("Old declaration of method:", self.old_method_Declaration)

        # Save method decls for abstract
        method_decl = self.token_stream_rewriter.getText(
            "",
            grand_parent_ctx.modifier(0).start.tokenIndex,
            ctx.formalParameters().stop.tokenIndex
        )
        self.methods[method_name] = method_decl
        if ctx.typeTypeOrVoid():
            insert_pos = ctx.typeTypeOrVoid().start.tokenIndex
        else:
            insert_pos = ctx.IDENTIFIER().symbol.tokenIndex
        self.token_stream_rewriter.insertBefore(
            program_name=self.token_stream_rewriter.DEFAULT_PROGRAM_NAME,
            index=insert_pos,
            text="abstract "
        )
        method_decl_with_abstract = self.token_stream_rewriter.getText(
            start=grand_parent_ctx.modifier(0).start.tokenIndex,
            stop=ctx.formalParameters().stop.tokenIndex
        )
        self.modified_methods[method_name] = method_decl_with_abstract

    # ---------------- LOCAL VARIABLES ----------------
    def enterLocalVariableDeclaration(self, ctx):
        if not self.current_method:
            return
        var_type = ctx.typeType().getText()
        var_name = ctx.variableDeclarators().variableDeclarator(0).variableDeclaratorId().getText()
        if (var_type, var_name) not in self.local_vars:
            self.local_vars.append((var_type, var_name))

        if self.params_injected:
            return

        extra_params = []
        if self.local_vars:
            extra_params = [f"{t} {n}" for t, n in self.local_vars]
        elif self.uses_instance_fields:
            receiver_type = self.current_class
            receiver_name = receiver_type[0].lower() + receiver_type[1:]
            extra_params = [f"{receiver_type} {receiver_name}"]
        else:
            return

        paren_index = self.old_method_Declaration.find("(")
        if paren_index == -1:
            return
        before = self.old_method_Declaration[:paren_index + 1]
        after = self.old_method_Declaration[paren_index + 1:]
        if after.strip().startswith(")"):
            self.modified_old_method_Declaration = before + ", ".join(extra_params) + after
        else:
            self.modified_old_method_Declaration = before + ", ".join(extra_params) + ", " + after
        self.params_injected = True
        print("Modified declaration (method signature):", self.modified_old_method_Declaration)


# ================= MAIN =================
def main(args):
    begin_time = time()
    stream = FileStream(args.file, encoding='utf8', errors='ignore')
    lexer = JavaLexer(stream)
    token_stream = CommonTokenStream(lexer)
    parser = JavaParserLabeled(token_stream)
    parse_tree = parser.compilationUnit()

    # --- Step 1: build symbol table ---
    # --- Step 1: build symbol table ---
    symbol_table = SymbolTable()
    field_listener = FieldUsageListener()
    field_listener.symbol_table = symbol_table  # assign externally
    walker = ParseTreeWalker()
    walker.walk(parse_tree, field_listener)

    # --- Step 2: refactor listener ---
    my_listener = StrategyPatternRefactoringListenerForSwitch(
        common_token_stream=token_stream,
        method_identifier='payAmount',
        symbol_table=symbol_table
    )
    walker.walk(parse_tree, my_listener)

    print('Compiler result:')
    print(my_listener.token_stream_rewriter.getDefaultText())

    with open('C:/Users/98910/Desktop/strategy/Movie.refactored.java', mode='w', newline='') as f:
        f.write(my_listener.token_stream_rewriter.getDefaultText())

    end_time = time()
    print("Execution time:", end_time - begin_time)


if __name__ == '__main__':
    argparser = argparse.ArgumentParser()
    argparser.add_argument(
        '-n', '--file',
        help='Input source',
        default=r'C:\Users\98910\Desktop\all_example_for_type_checking\Employee_Payment\Employee_Payment\src\Employee.java'
    )
    args_ = argparser.parse_args()
    main(args_)
