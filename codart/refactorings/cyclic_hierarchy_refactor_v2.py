from antlr4 import *
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParserLabeled import JavaParserLabeled
from codart.gen.JavaParserLabeledListener import JavaParserLabeledListener
from antlr4.tree.Tree import TerminalNodeImpl
import os


# -----------------------------
# Refactor Listener
# -----------------------------
class InlineLocalVariableListener(JavaParserLabeledListener):
    def __init__(self, variables_to_inline):
        """
        variables_to_inline: dict
            key = method_name
            value = list of tuples (var_name, replacement_expression)
        """
        self.variables_to_inline = variables_to_inline
        self.current_method = None
        self.replacements = []  # (start, stop, replacement_text)
        self.decls_to_remove = []  # (start, stop)

    def enterMethodDeclaration(self, ctx):
        self.current_method = ctx

    def exitMethodDeclaration(self, ctx):
        self.current_method = None

    def enterLocalVariableDeclaration(self, ctx):
        if not self.current_method:
            return
        method_name = self.current_method.IDENTIFIER().getText()
        if method_name not in self.variables_to_inline:
            return
        for var in ctx.variableDeclarators().variableDeclarator():
            var_name = var.variableDeclaratorId().IDENTIFIER().getText()
            for target_var, replacement in self.variables_to_inline[method_name]:
                if var_name == target_var:
                    # Mark declaration for removal
                    self.decls_to_remove.append((ctx.start.start, ctx.stop.stop + 1))

    def enterExpression(self, ctx):
        if not self.current_method:
            return
        method_name = self.current_method.IDENTIFIER().getText()
        if method_name not in self.variables_to_inline:
            return
        # Replace identifiers in expressions
        for child in ctx.getChildren():
            if isinstance(child, TerminalNodeImpl):
                text = child.getText()
                for target_var, replacement in self.variables_to_inline[method_name]:
                    if text == target_var:
                        self.replacements.append((child.symbol.start, child.symbol.stop + 1, replacement))


# -----------------------------
# Refactor single file
# -----------------------------
def refactor_java_file(file_path, variables_to_inline):
    input_stream = FileStream(file_path, encoding="utf-8")
    lexer = JavaLexer(input_stream)
    stream = CommonTokenStream(lexer)
    parser = JavaParserLabeled(stream)
    tree = parser.compilationUnit()

    listener = InlineLocalVariableListener(variables_to_inline)
    walker = ParseTreeWalker()
    walker.walk(listener, tree)

    with open(file_path, "r", encoding="utf-8") as f:
        code = f.read()

    # Apply replacements in reverse order
    for start, stop, replacement in sorted(listener.replacements, reverse=True):
        code = code[:start] + replacement + code[stop:]

    # Remove variable declarations in reverse order
    for start, stop in sorted(listener.decls_to_remove, reverse=True):
        code = code[:start] + code[stop:]

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(code)

    print(f"✅ Refactored {file_path}")


# -----------------------------
# Refactor entire directory
# -----------------------------
def refactor_java_directory(directory, detector_results):
    """
    detector_results: dict
        key = relative java file path
        value = dict(method_name -> [(var_name, replacement_expression)])
    """
    for root, _, files in os.walk(directory):
        for f in files:
            if f.endswith(".java"):
                rel_path = os.path.relpath(os.path.join(root, f), directory)
                if rel_path in detector_results:
                    refactor_java_file(os.path.join(root, f), detector_results[rel_path])


# -----------------------------
# Example Usage
# -----------------------------
if __name__ == "__main__":
    SRC_DIR = "C:/Users/98910/Desktop/CyclicHierarchyExample/src"

    # Output from your detector: file -> method -> [(var_name, replacement)]
    detector_results = {
        "org/apache/bcel/generic/ReferenceType.java": {
            "getFirstCommonSuperclass": [
                ("arrType1", "(ArrayType) this"),
                ("arrType2", "(ArrayType) t")
            ],
            "firstCommonSuperclass": [
                # could include more if needed
            ]
        }
    }

    refactor_java_directory(SRC_DIR, detector_results)
