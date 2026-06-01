# import pandas as pd
#
# # data = {
# #     "Metric": [
# #         "CSLOC_AVG","CSLOC_AVG","CSLOC_AVG","CSLOC_AVG",
# #         "NOM","NOM","NOM","NOM",
# #         "CBO","CBO"
# #     ],
# #
# #     "Stage": [
# #         "Before","After","Before","After",
# #         "Before","After","Before","After",
# #         "Before","After","Before","After",
# #         "Before","After","Before","After",
# #         "Before","After","Before","After",
# #         "Before","After","Before","After",
# #         "Before","After","Before","After",
# #         "Before","After","Before","After",
# #         "Before","After","Before","After",
# #         "Before","After","Before","After"
# #     ],
# #
# #     "Project": [
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava",
# #         "Weka","Weka","SciJava","SciJava"
# #     ],
# #
# #     "Value": [
# #         15.2, 12.1, 6.3, 5.5,   # CSLOC_AVG means
# #         8.4, 7.2, 4.1, 3.9,     # NOM means
# #         12.3, 10.8, 5.6, 4.7,    # CBO means
# #         15.2, 12.1, 6.3, 5.5,   # CSLOC_AVG means
# #         8.4, 7.2, 4.1, 3.9,     # NOM means
# #         12.3, 10.8, 5.6, 4.7,
# #         15.2, 12.1, 6.3, 5.5,   # CSLOC_AVG means
# #         8.4, 7.2, 4.1, 3.9,     # NOM means
# #         12.3, 10.8, 5.6, 4.7,
# #         12.3, 10.8, 5.6, 4.7
# #     ],
# #
# #     "Error": [
# #         3.1, 2.5, 1.8, 1.4,     # CSLOC_AVG std
# #         2.2, 1.9, 1.0, 0.8,     # NOM std
# #         2.9, 2.1, 1.3, 1.1,      # CBO std
# #         3.1, 2.5, 1.8, 1.4,     # CSLOC_AVG std
# #         2.2, 1.9, 1.0, 0.8,     # NOM std
# #         2.9, 2.1, 1.3, 1.1,
# #         3.1, 2.5, 1.8, 1.4,     # CSLOC_AVG std
# #         2.2, 1.9, 1.0, 0.8,     # NOM std
# #         2.9, 2.1, 1.3, 1.1,
# #         3.1, 2.5, 1.8, 1.4,     # CSLOC_AVG std
# #
# #     ]
# # }
# #
# # df = pd.DataFrame(data)
# # import pandas as pd
# # import numpy as np
# #
# # metrics = [
# #     "CSLOC_AVG", "NOM", "CBO", "RFC", "LCOM",
# #     "DIT", "WMC", "NOC", "LOC", "CYCLO"
# # ]
# #
# # projects = [
# #     "Weka",
# #     "SciJava-common",
# #     "Project3",
# #     "Project4",
# #     "Project5",
# #     "Project6"
# # ]
# #
# # stages = ["Before", "After"]
# #
# # rows = []
# #
# # # generate rows
# # for metric in metrics:
# #     for project in projects:
# #         for stage in stages:
# #
# #             rows.append({
# #                 "Metric": metric,
# #                 "Project": project,
# #                 "Stage": stage,
# #
# #                 # replace these with your real values
# #                 "Value": np.random.uniform(5, 20),
# #                 "Error": np.random.uniform(1, 5)
# #             })
# #
# # # create dataframe
# # df = pd.DataFrame(rows)
#
# # print(df.shape)   # should be (120, 5)
# # print(df.head())
#
# import pandas as pd
#
# # load csv
# df = pd.read_csv("plot.csv")
#
# # optional: ensure correct column capitalization to match your plotting code
# df = df.rename(columns={
#     "project": "Project",
#     "stage": "Stage",
#     "metric": "Metric",
#     "value": "Value",
#     "error": "Error"
# })
#
# # verify
# print(df.head())
#
# import matplotlib.pyplot as plt
# import numpy as np
#
# import math
#
# metrics = df["Metric"].unique()
#
# cols = 4
# rows = math.ceil(len(metrics) / cols)
#
# fig, axes = plt.subplots(rows, cols, figsize=(16, rows*4))
# axes = axes.flatten()
#
# for i, metric in enumerate(metrics):
#
#     ax = axes[i]
#     subset = df[df["Metric"] == metric]
#
#     for project in subset["Project"].unique():
#
#         p = subset[subset["Project"] == project]
#
#         ax.errorbar(
#             p["Stage"],
#             p["Value"],
#             yerr=p["Error"],
#             marker='o',
#             linestyle='--',
#             capsize=0.5,
#             label=project
#         )
#
#     ax.set_title(metric)
#     ax.set_xlabel("Stage")
#     ax.set_ylabel("Value")
#
# # remove empty plots
# for j in range(i+1, len(axes)):
#     fig.delaxes(axes[j])
#
# fig.legend(loc="upper right")
# plt.tight_layout()
# plt.show()
#
# # metrics = df["Metric"].unique()
# #
# # fig, axes = plt.subplots(1, len(metrics), figsize=(12,4))
# #
# # axes = np.atleast_1d(axes)   # FIX
# #
# # for ax, metric in zip(axes, metrics):
# #     subset = df[df["Metric"] == metric]
# #
# #     for project in subset["Project"].unique():
# #         p = subset[subset["Project"] == project]
# #
# #         ax.errorbar(
# #             p["Stage"],
# #             p["Value"],
# #             yerr=p["Error"],
# #             marker='o',
# #             linestyle='--',
# #             capsize=5,
# #             label=project
# #         )
# #
# #     ax.set_title(metric)
# #     ax.set_ylabel("Value")
# #
# # plt.legend()
# # plt.show()
#
#

import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import math

# load csv
df = pd.read_csv("all.csv")

# rename columns
df = df.rename(columns={
    "project": "Project",
    "stage": "Stage",
    "metric": "Metric",
    "value": "Value",
    "error": "Error"
})

metrics = df["Metric"].unique()
projects = df["Project"].unique()
stages = ["Before", "After"]

cols = 5
rows = math.ceil(len(metrics) / cols)

fig, axes = plt.subplots(rows, cols, figsize=(14, rows*2))
axes = axes.flatten()

# numeric positions for Before and After
x = np.arange(len(stages))

# offset width for projects
width = 0.04

# store legend handles only once
legend_handles = {}
legend_labels = {}

for i, metric in enumerate(metrics):

    ax = axes[i]
    subset = df[df["Metric"] == metric]

    for j, project in enumerate(projects):

        p = subset[subset["Project"] == project]

        if len(p) == 0:
            continue

        offset = (j - len(projects)/2) * width

        xpos = x + offset

        line = ax.errorbar(
            xpos,
            p["Value"],
            yerr=p["Error"],
            marker='o',
            linestyle='--',
            capsize=3,
            label=project,
        )

        # save only first handle for legend
        if project not in legend_handles:
            legend_handles[project] = line
            legend_labels[project] = project

    ax.set_title(metric)
    ax.set_xticks(x)
    ax.set_xticklabels(stages)
    ax.set_ylabel("Value")
    # ax.grid(True, alpha=0.1)

# remove empty plots
for j in range(i+1, len(axes)):
    fig.delaxes(axes[j])

# single clean legend
fig.legend(
    legend_handles.values(),
    legend_labels.values(),
    loc="upper right",

)

plt.tight_layout()
plt.show()