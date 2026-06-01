from scipy.stats import wilcoxon

# F1
f1_my = [100,100,100,100,100,100,100]
f1_jd = [100,0,100,100,100,66.6,75]
f1_ds = [100,0,100,0,0,0,100]

print("My vs JD:", wilcoxon(f1_my, f1_jd))
# print("My vs DS:", wilcoxon(f1_my, f1_ds))
# print("JD vs DS:", wilcoxon(f1_jd, f1_ds))