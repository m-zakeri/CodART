import sys
import os
from antlr4 import *
from codart.gen.JavaLexer import JavaLexer
from codart.gen.JavaParser import JavaParser


class MethodFieldListener(ParseTreeListener):
    def __init__(self):
        self.methods = []
        self.fields = []
        self.current_class = None
        self.superclass = None
        self.superclass_methods = set()  # To track methods from the superclass
        self.superclass_fields = set()  # To track fields from the superclass

    def enterClassDeclaration(self, ctx: JavaParser.ClassDeclarationContext):
        """ Capture the current class name and its superclass (if present) """
        self.current_class = ctx.IDENTIFIER().getText()  # Current class name
        self.superclass = None  # Default no superclass

        if ctx.typeList() and ctx.typeList().typeType():
            self.superclass = ctx.typeList().typeType(0).getText()  # Superclass name
            print(f"Class '{self.current_class}' extends '{self.superclass}'.")

            # At this point, we should look for methods and fields in the superclass
            # However, we don't have direct access to the superclass parse tree
            # We will assume the superclass methods and fields are predefined (e.g., using inheritance patterns).

    def enterMethodDeclaration(self, ctx: JavaParser.MethodDeclarationContext):
        """ Process method declarations and classify as internal or inherited """
        method_name = ctx.IDENTIFIER().getText()  # Get the method name
        method_type = 'internal'  # Assume method is internal unless proven otherwise

        # If the current class has a superclass and the method exists in superclass, classify as inherited
        if self.superclass and method_name in self.superclass_methods:
            method_type = 'inherited'

        # Append the method details to the methods list
        self.methods.append({
            'name': method_name,
            'type': method_type
        })

    def enterFieldDeclaration(self, ctx: JavaParser.FieldDeclarationContext):
        """ Process field declarations and classify as internal or inherited """
        # Get the field name and type
        field_name = ctx.variableDeclarators().getText()

        field_type = 'internal'  # Assume field is internal unless proven otherwise

        # If the current class has a superclass and the field exists in superclass, classify as inherited
        if self.superclass and field_name in self.superclass_fields:
            field_type = 'inherited'

        # Append the field details to the fields list
        self.fields.append({
            'name': field_name,
            'type': field_type
        })

    def enterConstructorDeclaration(self, ctx: JavaParser.ConstructorDeclarationContext):
        """ Detect constructor usage for inherited fields """
        # Constructor usually initializes fields from the superclass, like monthlyCost
        if self.superclass:
            # For simplicity, we assume that fields of the superclass are being used in the constructor
            print(f"Constructor in class '{self.current_class}' uses fields from superclass '{self.superclass}'.")


# Main function to parse a Java file
def parse_java_file(file_name):
    input_stream = FileStream(file_name)
    lexer = JavaLexer(input_stream)
    token_stream = CommonTokenStream(lexer)
    parser = JavaParser(token_stream)
    tree = parser.compilationUnit()

    # Create a listener and walk through the parse tree
    listener = MethodFieldListener()
    walker = ParseTreeWalker()
    walker.walk(listener, tree)

    return listener.methods, listener.fields


# Function to process all Java files in the provided directory
def process_java_files_in_directory(directory):
    methods = []
    fields = []

    # Loop through each file in the directory
    for filename in os.listdir(directory):
        file_path = os.path.join(directory, filename)

        # Only process Java files
        if filename.endswith(".java") and os.path.isfile(file_path):
            print(f"Processing file: {file_path}")
            file_methods, file_fields = parse_java_file(file_path)
            methods.extend(file_methods)
            fields.extend(file_fields)

    return methods, fields


# Main entry point for the script
if __name__ == '__main__':
    # Directly specify the directory path here (no command-line arguments)
    directory_path = "C:/Users/98910/Desktop/exa"  # Replace this with your directory path

    # Ensure the directory exists
    if not os.path.isdir(directory_path):
        print(f"Error: The provided path '{directory_path}' is not a valid directory.")
        sys.exit(1)

    # Process all Java files in the directory
    methods, fields = process_java_files_in_directory(directory_path)

    # Print the results
    print("\nMethods:")
    for method in methods:
        print(f"  - {method['name']} ({method['type']})")

    print("\nFields:")
    for field in fields:
        print(f"  - {field['name']} ({field['type']})")