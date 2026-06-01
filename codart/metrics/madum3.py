import os
import sys
os.add_dll_directory("C:\\Program Files\\SciTools\\bin\\pc-win64\\")
sys.path.append("C:\\Program Files\\SciTools\\bin\\pc-win64\\python")
import understand as und


# Open the Understand database (replace with your actual path)
db = und.open('C:/Users/98910/Desktop/exa/exa.und')

# Lookup the class
java_class = db.lookup('Class', 'organization.Department') [0]

# Get all members of the class
members = java_class.members()

# Access a specific field
field = None
for member in members:
    if member.name() == 'yourFieldName' and member.kind() == 'Variable':
        field = member
        break

if field:
    print(f"Field found: {field.name()}, Type: {field.type()}")

    # Get references for this field
    references = field.refs()
    for ref in references:
        print(f"Reference location: {ref.location()}")
else:
    print("Field not found.")

# Access a specific method
method = None
for member in members:
    if member.name() == 'yourMethodName' and member.kind() == 'Function':
        method = member
        break

if method:
    print(f"Method found: {method.name()}, Return type: {method.type()}")

    # Get references for this method
    references = method.refs()
    for ref in references:
        print(f"Reference location: {ref.location()}")
else:
    print("Method not found.")

# Close the database
db.close()

