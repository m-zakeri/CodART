import os

import networkx as nx
from design_4_testability.utils.utils import dir_total_size

BASE_DIR = 'C:/Users/98910/Desktop/src/benchmark/'
UBD_DIR = 'C:/Users/98910/Desktop/src/udb'
D4T_LOG_DIR = 'C:/Users/98910/Desktop/src/logs'

projects_info = dict()

# لیست تمام پروژه‌ها در مسیر مورد نظر
project_dirs = [d for d in os.listdir(BASE_DIR) if os.path.isdir(os.path.join(BASE_DIR, d))]

# بررسی و تنظیم اطلاعات هر پروژه
for project_name in project_dirs:
    full_project_path = os.path.join(BASE_DIR, project_name)
    base_dirs = [full_project_path]

    projects_info[project_name] = dict()
    projects_info[project_name]['size'] = dir_total_size(full_project_path)  # فرض بر اینکه تابع dir_total_size تعریف شده
    projects_info[project_name]['path'] = full_project_path
    projects_info[project_name]['base_dirs'] = base_dirs
    projects_info[project_name]['db_path'] = os.path.join(UBD_DIR, f'{project_name}.und')
    projects_info[project_name]['log_path'] = os.path.join(D4T_LOG_DIR, project_name, f'{project_name}_log.csv')

    log_dir = os.path.join(D4T_LOG_DIR, project_name)
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

# مرتب‌سازی پروژه‌ها بر اساس حجم فایل‌ها
# projects_info = dict(sorted(projects_info.items(), key=lambda item: item[0]))  # مرتب‌سازی بر اساس نام
