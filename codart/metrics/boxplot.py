import pandas as pd

df = pd.read_csv("boxplot.csv")

# Pivot so Before and After become columns
pivot_df = df.pivot_table(
    index=['project', 'metric'],
    columns='stage',
    values='value'
).reset_index()

# Compute delta
pivot_df['delta'] = pivot_df['After'] - pivot_df['Before']

print(pivot_df.head(10))

import seaborn as sns
import matplotlib.pyplot as plt

plt.figure(figsize=(5,4))
sns.boxplot(data=pivot_df, x='metric', y='delta')

plt.axhline(0, color='red')  # zero line
plt.title("Delta (After - Before) per Metric")
plt.ylabel("Δ Value")
plt.xlabel("Metric")
plt.xticks(rotation=45)
plt.tight_layout()
plt.show()