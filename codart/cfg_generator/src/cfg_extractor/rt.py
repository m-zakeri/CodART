import sys
print(sys.path)
sys.path.insert(0, r'F:\CodART\codart\antlr48')
sys.path.insert(0, r'F:\CodART\codart\cfg_generator\src\antlr\gen')
print(sys.path)
try:
    from antlr4 import FileStream, CommonTokenStream
    from JavaLexer import JavaLexer
    from JavaParser import JavaParser
    from JavaParserVisitor import JavaParserVisitor
    print("همه importها درستن!")
except Exception as e:
    print(f"خطا: {e}")