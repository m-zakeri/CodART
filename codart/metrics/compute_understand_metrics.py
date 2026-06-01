import os
import sys
import gc
import pandas as pd


# ---- CONFIGURE YOUR UNDERSTAND PATH ----
os.add_dll_directory("C:\\Program Files\\SciTools\\bin\\pc-win64\\")
sys.path.append("C:\\Program Files\\SciTools\\bin\\pc-win64\\python")

import understand as und


# ==========================================================
#                METRIC COMPUTATION ENGINE
# ==========================================================

class UnderstandMetrics:

    # ------------------------------------------------------
    # Built-in metrics (FASTER + SAFER)
    # ------------------------------------------------------

    @staticmethod
    def get_dit(cls):
        return cls.metric(["MaxInheritanceTree"])["MaxInheritanceTree"] or 0

    @staticmethod
    def get_noc(cls):
        return cls.metric(["CountClassDerived"])["CountClassDerived"] or 0

    @staticmethod
    def get_nop(cls):
        return cls.metric(["CountClassBase"])["CountClassBase"] or 0

    @staticmethod
    def get_cbo(cls):
        return cls.metric(["CountClassCoupled"])["CountClassCoupled"] or 0

    # ------------------------------------------------------
    # Custom Inheritance Metrics
    # ------------------------------------------------------

    @staticmethod
    def get_nim(cls):
        """
        Number of Inherited Methods
        """
        own_methods = {m.name() for m in cls.ents("Define", "Method")}
        inherited_methods = set()

        parents = cls.refs("Base", "Class")
        for ref in parents:
            parent = ref.ent()
            for m in parent.ents("Define", "Method"):
                if m.name() not in own_methods:
                    inherited_methods.add(m.name())

        return len(inherited_methods)

    @staticmethod
    def get_nmo(cls):
        """
        Number of Methods Overridden
        """
        own_methods = cls.ents("Define", "Method")
        parents = cls.refs("Base", "Class")

        parent_methods = set()
        for ref in parents:
            parent = ref.ent()
            for m in parent.ents("Define", "Method"):
                parent_methods.add(m.name())

        overridden = sum(1 for m in own_methods if m.name() in parent_methods)
        return overridden

    @staticmethod
    def get_noii(cls):
        """
        Number of Implemented Interfaces
        """
        return len(cls.refs("Implement", "Interface"))

    @staticmethod
    def get_noi_package(db, cls):
        """
        Number of Interfaces in the class package
        """
        class_name = cls.longname()
        package_name = ".".join(class_name.split(".")[:-1])

        package = db.lookup(package_name + "$", "Package")
        if not package:
            return 0

        package = package[0]
        interfaces = package.ents("Contain", "Interface ~Unknown ~Unresolved")
        return len(interfaces)

    @staticmethod
    def get_fanin(db, cls):
        """
        Number of classes calling this class
        """
        callers = set()
        for ref in cls.refs("Use", "Class"):
            callers.add(ref.ent().longname())
        return len(callers)

    @staticmethod
    def get_fanout(cls):
        """
        Number of classes used by this class
        """
        used = set()
        for ref in cls.refs("Use", "Class"):
            used.add(ref.ent().longname())
        return len(used)

        # ----------------------------------------
        # LEXICON / POLYMORPHISM METRICS
        # ----------------------------------------

    @staticmethod
    def get_lexicon_metrics(cls):

        tokens = []
        identifiers = []
        keywords = []
        operators = []
        unique_operators = set()

        assignments = 0
        semicolons = 0
        dots = 0
        return_print = 0
        conditional_jumps = 0
        unconditional_jumps = 0
        exceptions = 0
        new_objects = 0
        super_calls = 0

        assignment_ops = {
            '=', '+=', '-=', '*=', '/=', '%=',
            '&=', '|=', '^=', '<<=', '>>=', '>>>='
        }

        conditional_jump_keywords = {'if', 'switch'}
        unconditional_jump_keywords = {'break', 'continue'}
        exception_keywords = {'throw', 'throws', 'try', 'catch', 'finally'}
        return_print_keywords = {'return', 'print', 'println'}

        try:

            lexeme = cls.lexer(show_inactive=False).first()

            while lexeme:

                text = lexeme.text()
                token_type = lexeme.token()

                tokens.append(text)

                if token_type == "Identifier":
                    identifiers.append(text)

                if token_type == "Keyword":

                    keywords.append(text)

                    if text in conditional_jump_keywords:
                        conditional_jumps += 1

                    if text in unconditional_jump_keywords:
                        unconditional_jumps += 1

                    if text in exception_keywords:
                        exceptions += 1

                    if text in return_print_keywords:
                        return_print += 1

                    if text == "new":
                        new_objects += 1

                    if text == "super":
                        super_calls += 1

                if token_type == "Operator":

                    operators.append(text)
                    unique_operators.add(text)

                    if text in assignment_ops:
                        assignments += 1

                if text == ";":
                    semicolons += 1

                if text == ".":
                    dots += 1

                lexeme = lexeme.next()

        except:
            pass

        operators_without_assign = len(operators) - assignments

        return {

            "NOTK": len(tokens),
            "NOTKU": len(set(tokens)),

            "NOID": len(identifiers),
            "NOIDU": len(set(identifiers)),

            "NOKW": len(keywords),
            "NOKWU": len(set(keywords)),

            "NOASS": assignments,
            "NOOP": operators_without_assign,
            "NOOPU": len(unique_operators),

            "NOSC": semicolons,
            "NODOT": dots,

            "NOREPR": return_print,
            "NOCJST": conditional_jumps,
            "NOCUJST": unconditional_jumps,

            "NOEXST": exceptions,
            "NONEW": new_objects,
            "NOSUPER": super_calls
        }


# ==========================================================
#                 MAIN COMPUTATION FUNCTION
# ==========================================================

def compute_project_metrics(db_path, output_csv):

    db = und.open(db_path)

    try:
        classes = db.ents("Class ~Unknown ~Unresolved ~Jar ~Library")

        results = []

        print(f"[INFO] Found {len(classes)} classes.")

        for i, cls in enumerate(classes):

            if i % 100 == 0:
                print(f"[INFO] Processed {i}/{len(classes)} classes...")
                gc.collect()

            row = {
                "Class": cls.longname(),
                "DIT": UnderstandMetrics.get_dit(cls),
                "NOC": UnderstandMetrics.get_noc(cls),
                "NOP": UnderstandMetrics.get_nop(cls),
                "NIM": UnderstandMetrics.get_nim(cls),
                "NMO": UnderstandMetrics.get_nmo(cls),
                "NOII": UnderstandMetrics.get_noii(cls),
                "NOI": UnderstandMetrics.get_noi_package(db, cls),
                "FANIN": UnderstandMetrics.get_fanin(db, cls),
                "FANOUT": UnderstandMetrics.get_fanout(cls),
                "CBO": UnderstandMetrics.get_cbo(cls),
            }

            # ---- lexicon metrics ----
            lexicon_metrics = UnderstandMetrics.get_lexicon_metrics(cls)

            # merge dictionaries
            row.update(lexicon_metrics)

            results.append(row)

            # results.append(row)

        df = pd.DataFrame(results)
        df.fillna(0, inplace=True)
        # # Add summary row at bottom
        means = df.mean(numeric_only=True).round(3)
        stds = df.std(numeric_only=True).round(3)

        mean_row = {"Class": "PROJECT_MEAN", **means.to_dict()}
        std_row = {"Class": "PROJECT_STD", **stds.to_dict()}

        df = pd.concat([df, pd.DataFrame([mean_row, std_row])], ignore_index=True)

        # summary_row = {
        #     "Class": "PROJECT_AVERAGE",
        #     "DIT": round(df["DIT"].mean(), 3),
        #     "NOC": round(df["NOC"].mean(), 3),
        #     "NOP": round(df["NOP"].mean(), 3),
        #     "NIM": round(df["NIM"].mean(), 3),
        #     "NMO": round(df["NMO"].mean(), 3),
        #     "NOII": round(df["NOII"].mean(), 3),
        #     "NOI": round(df["NOI"].mean(), 3),
        #     "FANIN": round(df["NOI"].mean(), 3),
        #     "FANOUT": round(df["NOI"].mean(), 3),
        #     "CBO": round(df["NOI"].mean(), 3),
        #     # ---- lexicon metrics ----
        #     "NOTK": round(df["NOTK"].mean(), 3),
        #     "NOTKU": round(df["NOTKU"].mean(), 3),
        #
        #     "NOID": round(df["NOID"].mean(), 3),
        #     "NOIDU": round(df["NOIDU"].mean(), 3),
        #
        #     "NOKW": round(df["NOKW"].mean(), 3),
        #     "NOKWU": round(df["NOKWU"].mean(), 3),
        #
        #     "NOASS": round(df["NOASS"].mean(), 3),
        #     "NOOP": round(df["NOOP"].mean(), 3),
        #     "NOOPU": round(df["NOOPU"].mean(), 3),
        #
        #     "NOSC": round(df["NOSC"].mean(), 3),
        #     "NODOT": round(df["NODOT"].mean(), 3),
        #
        #     "NOREPR": round(df["NOREPR"].mean(), 3),
        #     "NOCJST": round(df["NOCJST"].mean(), 3),
        #     "NOCUJST": round(df["NOCUJST"].mean(), 3),
        #
        #     "NOEXST": round(df["NOEXST"].mean(), 3),
        #     "NONEW": round(df["NONEW"].mean(), 3),
        #     "NOSUPER": round(df["NOSUPER"].mean(), 3),
        # }
        # df = pd.concat([df, pd.DataFrame([summary_row])], ignore_index=True)
        output_csv = os.path.join(os.getcwd(), "metrics_output.csv")
        df.to_csv(output_csv, index=False)
        print(f"\n✅ Metrics saved to: {output_csv}")

        # ----------------------------------------------
        # PROJECT-LEVEL SUMMARY
        # ----------------------------------------------
        # print("\n========== PROJECT SUMMARY ==========")
        # print("Total Classes:", len(df))
        # print("Average DIT:", round(df["DIT"].mean(), 3))
        # print("Average NOC:", round(df["NOC"].mean(), 3))
        # print("Average NOP:", round(df["NOP"].mean(), 3))
        # print("Average NIM:", round(df["NIM"].mean(), 3))
        # print("Average NMO:", round(df["NMO"].mean(), 3))
        # print("Average NOII:", round(df["NOII"].mean(), 3))
        # print("Average NOI:", round(df["NOI"].mean(), 3))


        # print("Max DIT:", df["DIT"].max())
        # print("Average NOC:", round(df["NOC"].mean(), 3))

        return df

    finally:
        db.close()
        gc.collect()


# ==========================================================
#                         MAIN
# ==========================================================

if __name__ == "__main__":

    db_path = r"F:\benchmark-refactor\ant\ant.und"
    output_dir = r"F:\benchmark-refactor"

    compute_project_metrics(db_path, output_dir)
