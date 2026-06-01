import re
from antlr4 import InputStream, CommonTokenStream, FileStream
from codart.cfg_generator.src.antlr.gen.JavaLexer import JavaLexer
from codart.cfg_generator.src.antlr.gen.JavaParser import JavaParser
from codart.cfg_generator.src.antlr.gen.JavaParserVisitor import JavaParserVisitor


class JavaCodeAnalyzer(JavaParserVisitor):
    def __init__(self):
        super().__init__()
        self.local_variables = set()
        self.global_variables = {}
        self.defined_variables = set()
        self.result = []

        # Track current method context
        self.current_method_name = None
        self.current_method_is_void = False
        self.current_method_variables_used_in_calls = set()

        self.method_parameters = set()

    def visitMethodDeclaration(self, ctx: JavaParser.MethodDeclarationContext):
        """
        Extract method name, parameters, return type (to detect void), and used variables passed to other methods.
        """
        self.local_variables = set()

        method_name = ctx.methodHeader().methodDeclarator().Identifier().getText()
        parameters = []

        # ⬇️ پاک کردن پارامترهای قبلی متد قبلی
        self.method_parameters.clear()

        formal_parameter_list = ctx.methodHeader().methodDeclarator().formalParameterList()
        if formal_parameter_list:
            for param in formal_parameter_list.formalParameter():
                param_type = param.unannType().getText()
                param_name = param.variableDeclaratorId().Identifier().getText()
                parameters.append(f"{param_type} {param_name}")
                self.method_parameters.add(param_name)
                self.defined_variables.add(param_name)

        return_type = ctx.methodHeader().result().getText()
        self.current_method_name = method_name
        self.current_method_is_void = return_type == "void"
        self.current_method_variables_used_in_calls = set()

        self.result.append({
            "line": ctx.start.line,
            "method_name": method_name,
            "parameters": parameters,
        })

        # Traverse the method body
        super().visitMethodDeclaration(ctx)

        # If it's a void method and variables are passed to other methods (outputs)
        if self.current_method_is_void and self.current_method_variables_used_in_calls:
            self.result.append({
                "line": ctx.start.line,
                "method_name": method_name,
                "void_method_output_variables": list(self.current_method_variables_used_in_calls)
            })

        return None

    def visitLocalVariableDeclaration(self, ctx: JavaParser.LocalVariableDeclarationContext):
        """
        Extract a list of local variables defined in the current context.
        """
        variables = []

        if ctx.variableDeclaratorList():
            for var_decl in ctx.variableDeclaratorList().variableDeclarator():
                var_name = var_decl.variableDeclaratorId().Identifier().getText()
                variables.append(var_name)
                self.local_variables.add(var_name)
                self.defined_variables.add(var_name)

        if variables:
            self.result.append({
                "line": ctx.start.line,
                "local_variables": variables
            })

        return super().visitLocalVariableDeclaration(ctx)

    def visitAssignment(self, ctx: JavaParser.AssignmentContext):
        left_text = ctx.leftHandSide().getText()
        right_text = ctx.expression().getText() if ctx.expression() else ""

        all_used = self.extract_used_variables(left_text + " " + right_text)

        global_vars_in_line = []
        for var in all_used:
            if var not in self.defined_variables and var not in self.local_variables:
                if var not in self.global_variables:
                    self.global_variables[var] = ctx.start.line
                if var not in global_vars_in_line:
                    global_vars_in_line.append(var)

        if global_vars_in_line:
            self.result.append({
                "line": ctx.start.line,
                "global_variable": global_vars_in_line[0],
                "used_variables": global_vars_in_line
            })

        return super().visitAssignment(ctx)

    def visitExpression(self, ctx: JavaParser.ExpressionContext):
        """
        Detect usage of global variables in expressions (not just assignments).
        """
        if ctx.getText():
            used_vars = self.extract_used_variables(ctx.getText())
            for var in used_vars:
                if (var not in self.defined_variables and
                        var not in self.local_variables and
                        var not in self.method_parameters and
                        not self.is_keyword(var)):
                    if var not in self.global_variables:
                        self.global_variables[var] = ctx.start.line
        return super().visitExpression(ctx)

    def visitMethodInvocation(self, ctx: JavaParser.MethodInvocationContext):
        """
        Track method invocations and collect variables passed into method calls, including those in expressions.
        """
        parent_ctx = ctx.parentCtx
        is_assignment = isinstance(parent_ctx, JavaParser.AssignmentContext)

        if ctx.argumentList():
            argument_text = ctx.argumentList().getText()
            used_vars = self.extract_used_variables(argument_text)

            # For void methods, include local variables used in method calls as output variables
            output_vars = []
            if self.current_method_is_void:
                # Include local variables used in method calls (e.g., System.out.println)
                output_vars = [var for var in used_vars if
                               var not in self.method_parameters and
                               not self.is_keyword(var)]
                for var in output_vars:
                    self.current_method_variables_used_in_calls.add(var)

            # Log non-local, non-parameter variables used in method calls
            non_local_vars = [var for var in used_vars if
                              var not in self.defined_variables and
                              var not in self.local_variables and
                              var not in self.method_parameters and
                              not self.is_keyword(var)]

            if not is_assignment and non_local_vars:
                self.result.append({
                    "line": ctx.start.line,
                    "used_variables": non_local_vars
                })

            # Specifically check for System.out.println to mark output variables
            if "System.out.println" in ctx.getText() and output_vars:
                self.result.append({
                    "line": ctx.start.line,
                    "used_variables": output_vars,
                    "is_output": True  # Mark as output statement
                })

        return super().visitMethodInvocation(ctx)

    def visitReturnStatement(self, ctx: JavaParser.ReturnStatementContext):
        """
        Track variables used in return statements.
        """
        if ctx.expression():
            return_expr = ctx.expression().getText()
            used_vars = self.extract_used_variables(return_expr)

            if used_vars:
                self.result.append({
                    "line": ctx.start.line,
                    "used_variables": used_vars
                })

        return super().visitReturnStatement(ctx)

    def extract_used_variables(self, expression: str):
        expression = re.sub(r'"(?:\\.|[^"\\])*"', '', expression)
        all_identifiers = re.findall(r'\b[a-zA-Z_][a-zA-Z0-9_]*\b', expression)
        result = []
        for ident in all_identifiers:
            if f".{ident}" in expression:
                continue
            if not self.is_keyword(ident):
                result.append(ident)
        return sorted(set(result))

    @staticmethod
    def is_keyword(identifier: str):
        """
        Check if an identifier is a Java keyword.
        """
        java_keywords = {
            "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char", "class", "const",
            "continue", "default", "do", "double", "else", "enum", "extends", "final", "finally", "float", "for",
            "goto", "if", "implements", "import", "instanceof", "int", "interface", "long", "native", "new",
            "null", "package", "private", "protected", "public", "return", "short", "static", "strictfp",
            "super", "switch", "synchronized", "this", "throw", "throws", "transient", "try", "void", "volatile",
            "while"
        }
        return identifier in java_keywords

    def get_analysis_results(self):
        """
        Return the analysis results.
        """
        return {
            "defined_variables": self.defined_variables,
            "global_variables": self.global_variables
        }


def main(input_file):
    # Parse the Java file
    input_stream = FileStream(input_file, encoding="utf-8")
    lexer = JavaLexer(input_stream)
    token_stream = CommonTokenStream(lexer)
    parser = JavaParser(token_stream)

    # Build the parse tree
    tree = parser.compilationUnit()

    # Analyze the Java code
    analyzer = JavaCodeAnalyzer()
    analyzer.visit(tree)

    # Print analysis results
    results = analyzer.get_analysis_results()

    # Print global variables with their usage
    print("\nGlobal Variables:")
    for result in analyzer.result:
        if "global_variable" in result:
            print(
                f"Line {result['line']}: Global Variable: {result['global_variable']}, Used Variables: {result['used_variables']}")

    # Print analysis results
    print("\nAnalysis Results:")
    for result in analyzer.result:
        if "method_name" in result and "parameters" in result:
            print(f"Line {result['line']}: Method {result['method_name']} with Parameters: {result['parameters']}")
        elif "method_name" in result and "void_method_output_variables" in result:
            print(
                f"Line {result['line']}: Method {result['method_name']}, Void Method Output Variables: {result['void_method_output_variables']}")
        elif "used_variables" in result:
            print(f"Line {result['line']}: Used Variables: {result['used_variables']}")
    # Create a dictionary for used variables by line
    sorted_result = sorted(analyzer.result, key=lambda x: x.get('line', 0))

    used_variables_dict = {result["line"]: sorted(result["used_variables"]) for result in sorted_result if
                           "used_variables" in result}

    method_lines = {}
    for result in sorted_result:  # ✅ sorted
        if "method_name" in result:
            method_name = result["method_name"]
            start_line = result["line"]
            end_line = float('inf')
            for next_result in sorted_result:  # ✅ sorted for stable end_line
                if "method_name" in next_result and next_result["line"] > start_line:
                    end_line = next_result["line"] - 1
                    break
            method_lines[method_name] = (start_line, end_line)

    method_used_variables = {}
    for line, used_vars in sorted(used_variables_dict.items()):  # ✅ sort by line
        for method_name in sorted(method_lines.keys()):  # ✅ sort methods
            start_line, end_line = method_lines[method_name]
            if start_line <= line <= end_line:
                if method_name not in method_used_variables:
                    method_used_variables[method_name] = []
                method_used_variables[method_name].append((line, sorted(used_vars)))  # ✅ sort vars
                break

    filtered_used_variables_dict = {}
    for method_name in sorted(method_used_variables.keys()):  # ✅ sort
        lines = sorted(method_used_variables[method_name])  # ✅ sort by line (tuple first elem)
        if len(lines) > 1:
            for line, used_vars in lines:
                filtered_used_variables_dict[line] = sorted(used_vars)  # ✅ sort

    print("\nFiltered Used Variables Dict (sorted):", {k: v for k, v in sorted(filtered_used_variables_dict.items())})
    return filtered_used_variables_dict


if __name__ == "__main__":
    input_file = "F:\\CodART\\codart\\cfg_generator\\test\\f.java"
    main(input_file)