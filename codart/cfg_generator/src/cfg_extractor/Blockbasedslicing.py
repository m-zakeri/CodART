#
#
# import json
# from collections import defaultdict, deque  # ✅ Added deque for stable DFS
# import random
# from antlr4 import ParseTreeWalker, CommonTokenStream, FileStream
#
# from codart.cfg_generator.src.antlr.gen.JavaParser import JavaParser
# from codart.cfg_generator.src.cfg_from_stdin import main as main_cfg
# from CDG import main as main_cdg, CDGExtractorVisitor
# from BackwardSlicing import main as back_main
# from codart.cfg_generator.src.cfg_extractor.output import main as output_main
# from codart.cfg_generator.src.antlr.gen.JavaLexer import JavaLexer
# from codart.cfg_generator.src.antlr.gen.JavaParserListener import JavaParserListener
# import os
#
#
# class ProgramSlicer:
#     def track_blocks_in_file(self, file_path):
#         input_stream = FileStream(file_path, encoding='utf-8')
#         lexer = JavaLexer(input_stream)
#         stream = CommonTokenStream(lexer)
#         parser = JavaParser(stream)
#         tree = parser.compilationUnit()
#
#         # Generate the PDG using the visitor pattern
#         pdg_visitor = CDGExtractorVisitor()
#         pdg_visitor.visit(tree)
#
#         # Track blocks for brace closures
#         block_tracker = self.BlockTracker()
#         walker = ParseTreeWalker()
#         walker.walk(block_tracker, tree)
#
#         # Track return statements
#         return_tracker = self.ReturnStatementTracker()
#         walker.walk(return_tracker, tree)
#
#         return block_tracker.get_blocks(), return_tracker.get_return_lines()
#
#     class BlockTracker(JavaParserListener):
#         def __init__(self):
#             self.blocks = []
#             self.brace_stack = []
#
#         def enterBlock(self, ctx):
#             start_line = ctx.start.line
#             self.brace_stack.append(start_line)
#
#         def exitBlock(self, ctx):
#             if self.brace_stack:
#                 start_line = self.brace_stack.pop()
#                 end_line = ctx.stop.line
#                 self.blocks.append({'start_line': start_line, 'end_line': end_line})
#
#         def get_blocks(self):
#             return self.blocks
#
#     class ReturnStatementTracker(JavaParserListener):
#         def __init__(self):
#             self.return_lines = set()
#
#         def enterReturnStatement(self, ctx):
#             """Track lines containing return statements"""
#             self.return_lines.add(ctx.start.line)
#
#         def get_return_lines(self):
#             return self.return_lines
#
#     def find_reachable_blocks(self, cfg_nodes_list):
#         reachable_blocks_list = []
#         for cfg_nodes in cfg_nodes_list:
#             # ✅ Sort cfg_nodes by basic node id for stable graph
#             cfg_nodes = sorted(cfg_nodes, key=lambda x: x.get('basic node id', 0))
#             graph = defaultdict(list)
#             for node in cfg_nodes:
#                 current_id = node['basic node id']
#                 # ✅ Sort next_node for stable neighbor iteration
#                 for next_node in sorted(node.get('next node', [])):
#                     graph[current_id].append(next_node)
#
#             def dfs(node_id, path):
#                 reachable = set()
#                 # ✅ Use deque for stable stack
#                 stack = deque([(node_id, set(path))])
#                 while stack:
#                     current, path = stack.pop()  # LIFO
#                     if current in path:
#                         continue
#                     reachable.add(current)
#                     path.add(current)
#                     # ✅ Sort neighbors for stable DFS
#                     for neighbor in sorted(graph.get(current, [])):
#                         if neighbor > current and neighbor not in path:
#                             stack.append((neighbor, path.copy()))
#                 return reachable
#
#             reachable_blocks = {}
#             for node in cfg_nodes:
#                 node_id = node['basic node id']
#                 next_nodes = node.get('next node', [])
#
#                 if not next_nodes:
#                     reachable_blocks[node_id] = {node_id}
#                 else:
#                     if any(next_node < node_id for next_node in next_nodes):
#                         reachable_blocks[node_id] = {node_id}
#                     else:
#                         reachable_blocks[node_id] = dfs(node_id, set())
#
#             # ✅ Keep values as set, only sort keys for stable output
#             reachable_blocks = {k: v for k, v in sorted(reachable_blocks.items())}
#             reachable_blocks_list.append(reachable_blocks)
#         return reachable_blocks_list
#
#     def calculate_all_dominating_blocks_by_line(self, cdg_list):
#         all_doms_list = []
#         for cdg in cdg_list:
#             # ✅ Sort cdg by node id for stable traversal
#             cdg = sorted(cdg, key=lambda x: x.get('node id', 0))
#
#             def calculate_dominating_blocks_by_line(line_number):
#                 target_block = next((block for block in cdg if line_number in block.get('line', [])), None)
#                 if not target_block:
#                     return []
#
#                 previous_nodes = target_block.get('previous node', [])
#                 if not previous_nodes:
#                     return []
#
#                 prev_node_id = previous_nodes[0]['id']
#                 prev_node = next((block for block in cdg if block['node id'] == prev_node_id), None)
#
#                 if len(prev_node['next node']) == 1 and prev_node['next node'][0]['id'] == target_block['node id']:
#                     return [target_block]
#
#                 def dfs(node_id, visited):
#                     if node_id in visited:
#                         return
#                     visited.add(node_id)
#                     current_block = next((block for block in cdg if block['node id'] == node_id), None)
#                     if current_block:
#                         # ✅ Sort next_node for stable DFS
#                         for next_node in sorted(current_block.get('next node', []), key=lambda x: x['id']):
#                             dfs(next_node['id'], visited)
#
#                 visited_blocks = set()
#                 # ✅ Sort next_node for stable iteration
#                 for next_node in sorted(prev_node.get('next node', []), key=lambda x: x['id']):
#                     dfs(next_node['id'], visited_blocks)
#
#                 visited_blocks.add(target_block['node id'])
#
#                 return [block for block in cdg if block['node id'] in visited_blocks]
#
#             all_doms = {}
#             for block in cdg:
#                 for line in block.get('line', []):
#                     dominating_blocks = calculate_dominating_blocks_by_line(line)
#                     # ✅ Sort dominating lines for stable output
#                     all_doms[line] = sorted(set(line for block in dominating_blocks for line in block.get('line', [])))
#
#             # ✅ Sort all_doms by line for stable output
#             all_doms = {k: v for k, v in sorted(all_doms.items())}
#             all_doms_list.append(all_doms)
#             print("dommm", all_doms)
#         return all_doms_list
#
#     def map_lines_to_basic_blocks(self, cfg_list):
#         line_to_basic_block_list = []
#         basic_block_to_lines_list = []
#         for cfg_nodes in cfg_list:
#             # ✅ Sort cfg_nodes for stable mapping
#             cfg_nodes = sorted(cfg_nodes, key=lambda x: x.get('basic node id', 0))
#             line_to_basic_block = {}
#             basic_block_to_lines = {}
#             for node in cfg_nodes:
#                 basic_block_id = node['basic node id']
#                 lines = node['line']
#                 for line in lines:
#                     line_to_basic_block[int(line)] = basic_block_id
#                 basic_block_to_lines[basic_block_id] = set(map(int, lines))
#             # ✅ Sort dictionaries for stable output
#             line_to_basic_block_list.append({k: v for k, v in sorted(line_to_basic_block.items())})
#             basic_block_to_lines_list.append({k: sorted(v) for k, v in sorted(basic_block_to_lines.items())})
#         return line_to_basic_block_list, basic_block_to_lines_list
#
#     def calculate_reachable_blocks_by_line(self, reachable_blocks_list, line_to_basic_block_list,
#                                            basic_block_to_lines_list):
#         reachable_blocks_by_line_list = []
#         for reachable_blocks, line_to_basic_block, basic_block_to_lines in zip(reachable_blocks_list,
#                                                                                line_to_basic_block_list,
#                                                                                basic_block_to_lines_list):
#             reachable_blocks_by_line = {}
#             for line, basic_block_id in sorted(line_to_basic_block.items()):  # ✅ Sort by line
#                 reachable_basic_blocks = reachable_blocks.get(basic_block_id, set())
#                 reachable_lines = set()
#                 for block_id in sorted(reachable_basic_blocks):  # ✅ Sort block ids
#                     reachable_lines.update(basic_block_to_lines.get(block_id, set()))
#                 reachable_blocks_by_line[line] = sorted(reachable_lines)  # Already sorted
#             # ✅ Sort by line for stable output
#             reachable_blocks_by_line_list.append({k: v for k, v in sorted(reachable_blocks_by_line.items())})
#         return reachable_blocks_by_line_list
#
#     def format_reachable_blocks_by_line_output(self, reachable_blocks_by_line_list):
#         formatted_output_list = []
#         for reachable_blocks_by_line in reachable_blocks_by_line_list:
#             formatted_output = []
#             for line, reachable_lines in sorted(reachable_blocks_by_line.items()):  # ✅ Sort by line
#                 formatted_output.append(f"R(L{line}): {reachable_lines}")
#             formatted_output_list.append(formatted_output)
#         return formatted_output_list
#
#     def convert_dominating_blocks_to_basic_blocks(self, dominating_blocks_by_line_list, line_to_basic_block_list):
#         dominating_blocks_by_basic_block_list = []
#         for dominating_blocks_by_line, line_to_basic_block in zip(dominating_blocks_by_line_list,
#                                                                   line_to_basic_block_list):
#             dominating_blocks_by_basic_block = {}
#             for line, dominating_lines in sorted(dominating_blocks_by_line.items()):  # ✅ Sort by line
#                 basic_block_ids = [block for l, block in line_to_basic_block.items() if l == line]
#                 if not basic_block_ids:
#                     print(f"⚠️ Warning: No basic block found for line {line}")
#                     continue
#                 dominating_basic_blocks = set()
#                 for dominating_line in sorted(dominating_lines):  # ✅ Sort dominating lines
#                     blocks = [block for l, block in line_to_basic_block.items() if l == dominating_line]
#                     if not blocks:
#                         print(f"⚠️ Warning: No basic block found for dominating line {dominating_line}")
#                     else:
#                         dominating_basic_blocks.update(blocks)
#                 for block_id in sorted(basic_block_ids):  # ✅ Sort block ids
#                     dominating_blocks_by_basic_block[block_id] = sorted(dominating_basic_blocks)  # Already sorted
#             # ✅ Sort by block id
#             dominating_blocks_by_basic_block_list.append(
#                 {k: v for k, v in sorted(dominating_blocks_by_basic_block.items())})
#         return dominating_blocks_by_basic_block_list
#
#     def format_dominating_blocks_output(self, dominating_blocks_by_basic_block_list):
#         formatted_output_list = []
#         for dominating_blocks_by_basic_block in dominating_blocks_by_basic_block_list:
#             formatted_output = []
#             for basic_block_id, dominating_basic_blocks in sorted(
#                     dominating_blocks_by_basic_block.items()):  # ✅ Sort by block id
#                 formatted_output.append(f"D(B{basic_block_id}): {dominating_basic_blocks}")
#             formatted_output_list.append(formatted_output)
#         return formatted_output_list
#
#     def format_dominating_blocks_by_line_output(self, dominating_blocks_by_line_list):
#         formatted_output_list = []
#         for dominating_blocks_by_line in dominating_blocks_by_line_list:
#             formatted_output = []
#             for line, dominating_lines in sorted(dominating_blocks_by_line.items()):  # ✅ Sort by line
#                 formatted_output.append(f"D(L{line}): {dominating_lines}")
#             formatted_output_list.append(formatted_output)
#         return formatted_output_list
#
#     def calculate_boundary_blocks(self, cfg_list, reachable_blocks_list, dominating_blocks_list):
#         boundary_blocks_list = []
#         for cfg_nodes, reachable_blocks, dominating_blocks in zip(cfg_list, reachable_blocks_list,
#                                                                   dominating_blocks_list):
#             # ✅ Sort reachable_blocks and dominating_blocks for stable intersection
#             intersection_results = {
#                 block_id: reachable_blocks & set(dominating_blocks.get(block_id, set()))
#                 for block_id, reachable_blocks in sorted(reachable_blocks.items())  # ✅ Sort by block id
#                 if block_id in dominating_blocks
#             }
#
#             # ✅ Sort cfg_nodes for stable line mapping
#             line_to_basic_node = {
#                 int(line): node['basic node id']
#                 for node in sorted(cfg_nodes, key=lambda x: x.get('basic node id', 0))  # ✅ Sort by node id
#                 for line in node['line']
#             }
#
#             line_boundary_blocks = {line: [] for line in sorted(line_to_basic_node.keys())}  # ✅ Sort lines
#
#             for line, basic_node_id in sorted(line_to_basic_node.items()):  # ✅ Sort by line
#                 for block_id, intersection in sorted(intersection_results.items()):  # ✅ Sort by block id
#                     if basic_node_id in intersection:
#                         line_boundary_blocks[line].append(block_id)
#
#             # ✅ Sort boundary blocks for each line
#             line_boundary_blocks = {k: sorted(v) for k, v in sorted(line_boundary_blocks.items())}
#             boundary_blocks_list.append(line_boundary_blocks)
#         return boundary_blocks_list
#
#     def calculate_reachables_for_boundary_blocks(self, boundary_blocks_list, reachable_blocks_list):
#         line_reachable_blocks_list = []
#         for boundary_blocks, reachable_blocks in zip(boundary_blocks_list, reachable_blocks_list):
#             line_reachable_blocks = {}
#             for line, boundary_blocks_list in sorted(boundary_blocks.items()):  # ✅ Sort by line
#                 line_reachable_blocks[line] = {
#                     block: sorted(reachable_blocks.get(block, set()))  # ✅ Sort reachable blocks
#                     for block in sorted(boundary_blocks_list)  # ✅ Sort boundary blocks
#                 }
#             # ✅ Sort by line
#             line_reachable_blocks_list.append({k: v for k, v in sorted(line_reachable_blocks.items())})
#         return line_reachable_blocks_list
#
#     def get_lines_for_reachable_blocks(self, cfg_list, reachable_blocks_for_boundary_list):
#         lines_for_reachable_blocks_list = []
#         for cfg_nodes, reachable_blocks_for_boundary in zip(cfg_list, reachable_blocks_for_boundary_list):
#             # ✅ Sort cfg_nodes for stable block-to-line mapping
#             block_to_lines = {
#                 node['basic node id']: set(map(int, node['line']))
#                 for node in sorted(cfg_nodes, key=lambda x: x.get('basic node id', 0))  # ✅ Sort by node id
#             }
#
#             lines_for_reachable_blocks = {}
#             for line, reachable_blocks in sorted(reachable_blocks_for_boundary.items()):  # ✅ Sort by line
#                 lines_for_reachable_blocks[line] = {
#                     block: sorted({line for block_id in reachable_blocks for line in block_to_lines.get(block_id, [])})
#                     for block, reachable_blocks in sorted(reachable_blocks.items())  # ✅ Sort by block
#                 }
#             # ✅ Sort by line
#             lines_for_reachable_blocks_list.append({k: v for k, v in sorted(lines_for_reachable_blocks.items())})
#         return lines_for_reachable_blocks_list
#
#     def compute_common_slicing(self, dict_1, dict_2):
#         """
#         Calculates the intersection between slicing lines and block lines for all variables.
#         """
#         dict_2_flat = {}
#         for item in dict_2:
#             dict_2_flat.update(item)
#
#         result = {}
#         for key in sorted(dict_1.keys()):  # ✅ Sort by line
#             if key not in dict_2_flat:
#                 continue
#
#             slicing_aggregate = set()
#             duplicate_aggregate = set()
#
#             # ✅ Sort variables for stable iteration
#             for var_data in [dict_1[key][v] for v in sorted(dict_1[key].keys())]:
#                 slicing_aggregate.update(*var_data.get('main_slicing', []))
#                 duplicate_aggregate.update(var_data.get('duplicate_lines', []))
#
#             if not slicing_aggregate and not duplicate_aggregate:
#                 continue
#
#             matched_blocks = []
#             for block, lines in sorted(dict_2_flat[key].items()):  # ✅ Sort by block
#                 lines_set = set(lines)
#                 common_slicing = slicing_aggregate & lines_set
#                 common_duplicates = duplicate_aggregate & lines_set
#
#                 if common_slicing or common_duplicates:
#                     matched_blocks.append({
#                         f"B{block}": {
#                             "main_slicing": sorted(common_slicing),
#                             "duplicate_lines": sorted(common_duplicates)
#                         }
#                     })
#
#             if matched_blocks:
#                 # ✅ Sort matched_blocks by block id (B1, B2, ...)
#                 matched_blocks.sort(key=lambda x: int(next(iter(x))[1:]))
#                 result[key] = matched_blocks
#
#         # ✅ Sort result by key for stable output
#         result = {k: v for k, v in sorted(result.items())}
#         return result
#
#     def adjust_slicing_with_braces(self, slicing_data, blocks, return_lines):
#         """
#         Checks if a line with an opening brace is present in main_slicing or duplicate_lines,
#         and if so, also adds the corresponding closing brace. Also removes return statement lines.
#         """
#         brace_pairs = {block['start_line']: block['end_line'] for block in blocks}
#
#         for key, block_list in sorted(slicing_data.items()):  # ✅ Sort by key
#             for block_data in block_list:  # Already sorted by block id in compute_common_slicing
#                 for block_id, values in block_data.items():
#                     # Remove return statement lines from main_slicing and duplicate_lines
#                     updated_main_slicing = set(values['main_slicing']) - return_lines
#                     updated_duplicate_lines = set(values['duplicate_lines']) - return_lines
#
#                     # Process main_slicing - Add corresponding closing brace for opening braces
#                     for line in sorted(updated_main_slicing):  # ✅ Sort for stability
#                         if line in brace_pairs:
#                             updated_main_slicing.add(brace_pairs[line])
#                     values['main_slicing'] = sorted(updated_main_slicing)
#
#                     # Process duplicate_lines - Add corresponding closing brace for opening braces
#                     for line in sorted(updated_duplicate_lines):  # ✅ Sort for stability
#                         if line in brace_pairs:
#                             updated_duplicate_lines.add(brace_pairs[line])
#                     values['duplicate_lines'] = sorted(updated_duplicate_lines)
#
#         return slicing_data
#
#     def detect_high_overlap_duplicates(self, all_functions_results, threshold=0.75):
#         """
#         Return a sorted list of function names whose duplicate_lines
#         between at least one pair of outputs have overlap > threshold.
#         Overlap = |common_duplicates| / |union_duplicates|
#         """
#         high_overlap = set()
#
#         for func in all_functions_results:
#             func_name = func.get("function")
#             slicing_result = func.get("slicing_result", {})
#
#             # collect duplicate_lines sets for each output line
#             output_duplicates = []
#             for line, blocks in slicing_result.items():
#                 dups = set()
#                 for block in blocks:
#                     for _, block_data in block.items():
#                         dups.update(block_data.get("duplicate_lines", []))
#                 if dups:
#                     output_duplicates.append(dups)
#
#             if len(output_duplicates) < 2:
#                 continue  # نیاز به حداقل دو خروجی برای مقایسه
#
#             found = False
#             for i in range(len(output_duplicates)):
#                 for j in range(i + 1, len(output_duplicates)):
#                     s1, s2 = output_duplicates[i], output_duplicates[j]
#                     union = s1 | s2
#                     if not union:
#                         continue
#                     overlap_ratio = len(s1 & s2) / len(union)
#                     if overlap_ratio > threshold:  # طبق خواستت، strict '>'
#                         high_overlap.add(func_name)
#                         found = True
#                         break
#                 if found:
#                     break
#
#         return sorted(high_overlap)
#
#     def select_random_block(self, all_functions_results):
#         """
#         از بین متدهای باقی‌مانده، برای هر متد یک بلوک تصادفی انتخاب می‌کند
#         که:
#           1. duplicate_lines خالی نباشد
#           2. main_slicing خالی نباشد
#           3. duplicate_lines و main_slicing یکسان نباشند
#         """
#         selected_result = []
#
#         for func in all_functions_results:
#             func_name = func["function"]
#             slicing_result = func.get("slicing_result", {})
#
#             # همه‌ی بلوک‌های معتبر جمع‌آوری می‌شوند
#             valid_blocks = []
#             for line, blocks in slicing_result.items():
#                 for block in blocks:
#                     for _, block_data in block.items():
#                         dups = block_data.get("duplicate_lines", [])
#                         slicing = block_data.get("main_slicing", [])
#                         if dups and slicing and dups != slicing:
#                             valid_blocks.append(block_data)
#
#             if valid_blocks:
#                 chosen_block = random.choice(valid_blocks)
#                 selected_result.append({
#                     "function": func_name,
#                     "selected_block": chosen_block
#                 })
#
#         return selected_result
#     def main(self, file_path):
#
#         os.environ["PYTHONHASHSEED"] = "0"
#
#         with open(file_path, "r", encoding="utf-8") as f:
#             src = f.read()
#         with open(file_path, "w", encoding="utf-8", newline="\n") as f:
#             f.write(src)
#
#         cfg_list = main_cfg(file_path)
#         cdg_list = main_cdg(file_path, CDGExtractorVisitor())
#
#         all_functions_results = []
#
#         # ✅ Sort cfg_list and cdg_list by function name for stable pairing
#         cfg_list = sorted(cfg_list, key=lambda x: x[0].get('function name', '') if x else '')
#         cdg_list = sorted(cdg_list, key=lambda x: x[0].get('function name', '') if x else '')
#
#         for func_index, (cfg_nodes, cdg_nodes) in enumerate(zip(cfg_list, cdg_list)):
#             func_name = cfg_nodes[0].get("function name", f"Function_{func_index}")
#             print("=" * 100)
#             print(f"🔹 Analyzing function: {func_name}")
#             print("=" * 100)
#
#             reachable_blocks_list = self.find_reachable_blocks([cfg_nodes])
#             line_to_basic_block_list, basic_block_to_lines_list = self.map_lines_to_basic_blocks([cfg_nodes])
#             reachable_blocks_by_line_list = self.calculate_reachable_blocks_by_line(
#                 reachable_blocks_list, line_to_basic_block_list, basic_block_to_lines_list
#             )
#
#             all_dominating_blocks_by_line_list = self.calculate_all_dominating_blocks_by_line([cdg_nodes])
#             dominating_blocks_by_basic_block_list = self.convert_dominating_blocks_to_basic_blocks(
#                 all_dominating_blocks_by_line_list, line_to_basic_block_list
#             )
#
#             boundary_blocks_list = self.calculate_boundary_blocks(
#                 [cfg_nodes], reachable_blocks_list, dominating_blocks_by_basic_block_list
#             )
#             reachable_blocks_for_boundary_list = self.calculate_reachables_for_boundary_blocks(
#                 boundary_blocks_list, reachable_blocks_list
#             )
#             lines_for_reachable_blocks_list = self.get_lines_for_reachable_blocks(
#                 [cfg_nodes], reachable_blocks_for_boundary_list
#             )
#
#             filtered_used_variables_dict = output_main(file_path)
#             slicing_data = back_main(file_path, filtered_used_variables_dict)
#             output = self.compute_common_slicing(slicing_data, lines_for_reachable_blocks_list)
#
#             # Track blocks and return statements
#             blocks, return_lines = self.track_blocks_in_file(file_path)
#
#             # Print return lines for debugging
#             print(f"Return statement lines found: {sorted(return_lines)}")
#
#             # Adjust slicing with braces and remove return statements
#             adjusted_output = self.adjust_slicing_with_braces(output, blocks, return_lines)
#
#             # ✅ Stable function result with sorted keys
#             function_result = {
#                 "function": func_name,
#                 "slicing_result": {k: v for k, v in sorted(adjusted_output.items())}  # ✅ Sort by line
#             }
#             all_functions_results.append(function_result)
#
#             for key, value in sorted(adjusted_output.items()):  # ✅ Sort for stable printing
#                 print(f"Key: {key}")
#                 for item in value:
#                     for sub_key, sub_value in sorted(item.items()):  # ✅ Sort by block id
#                         print(f"  {sub_key}:")
#                         print(f"    main_slicing: {sub_value['main_slicing']}")
#                         print(f"    duplicate_lines: {sub_value['duplicate_lines']}")
#
#         # ✅ Sort all_functions_results by function name for stable output
#         all_functions_results = sorted(all_functions_results, key=lambda x: x['function'])
#
#         print("all_functions_results (sorted):", json.dumps(all_functions_results, indent=2, sort_keys=True))
#
#         high_overlap_methods = self.detect_high_overlap_duplicates(all_functions_results, threshold=0.75)
#         print("High overlapped methods (duplicate_lines only):", high_overlap_methods)
#
#         if high_overlap_methods:
#             high_set = set(high_overlap_methods)
#             all_functions_results = [f for f in all_functions_results if f.get("function") not in high_set]
#             all_functions_results = sorted(all_functions_results, key=lambda x: x['function'])
#             print("all_functions_results (sorted):", json.dumps(all_functions_results, indent=2, sort_keys=True))
#         else:
#             print("all_functions_results (sorted):", json.dumps(all_functions_results, indent=2, sort_keys=True))
#         selected_result = self.select_random_block(all_functions_results)
#         print("selected_result:", json.dumps(selected_result, indent=2, sort_keys=True))
#
#         return selected_result
#
#
# if __name__ == "__main__":
#     file_path = "F:\\CodART\\codart\\cfg_generator\\test\\f.java"
#     slicer = ProgramSlicer()
#     slicer.main(file_path)

import json
from collections import defaultdict, deque
import random
from antlr4 import ParseTreeWalker, CommonTokenStream, FileStream

from codart.cfg_generator.src.antlr.gen.JavaParser import JavaParser
from codart.cfg_generator.src.cfg_from_stdin import main as main_cfg
from CDG import main as main_cdg, CDGExtractorVisitor
from BackwardSlicing import main as back_main
from codart.cfg_generator.src.cfg_extractor.output import main as output_main
from codart.cfg_generator.src.antlr.gen.JavaLexer import JavaLexer
from codart.cfg_generator.src.antlr.gen.JavaParserListener import JavaParserListener
import os


class ProgramSlicer:
    def track_blocks_in_file(self, file_path):
        input_stream = FileStream(file_path, encoding='utf-8')
        lexer = JavaLexer(input_stream)
        stream = CommonTokenStream(lexer)
        parser = JavaParser(stream)
        tree = parser.compilationUnit()

        # Generate the PDG using the visitor pattern
        pdg_visitor = CDGExtractorVisitor()
        pdg_visitor.visit(tree)

        # Track blocks for brace closures
        block_tracker = self.BlockTracker()
        walker = ParseTreeWalker()
        walker.walk(block_tracker, tree)

        # Track return statements
        return_tracker = self.ReturnStatementTracker()
        walker.walk(return_tracker, tree)

        return block_tracker.get_blocks(), return_tracker.get_return_lines()

    class BlockTracker(JavaParserListener):
        def __init__(self):
            self.blocks = []
            self.brace_stack = []

        def enterBlock(self, ctx):
            start_line = ctx.start.line
            self.brace_stack.append(start_line)

        def exitBlock(self, ctx):
            if self.brace_stack:
                start_line = self.brace_stack.pop()
                end_line = ctx.stop.line
                self.blocks.append({'start_line': start_line, 'end_line': end_line})

        def get_blocks(self):
            return self.blocks

    class ReturnStatementTracker(JavaParserListener):
        def __init__(self):
            self.return_lines = set()

        def enterReturnStatement(self, ctx):
            """Track lines containing return statements"""
            self.return_lines.add(ctx.start.line)

        def get_return_lines(self):
            return self.return_lines

    def find_reachable_blocks(self, cfg_nodes_list):
        reachable_blocks_list = []
        for cfg_nodes in cfg_nodes_list:
            cfg_nodes = sorted(cfg_nodes, key=lambda x: x.get('basic node id', 0))
            graph = defaultdict(list)
            for node in cfg_nodes:
                current_id = node['basic node id']
                for next_node in sorted(node.get('next node', [])):
                    graph[current_id].append(next_node)

            def dfs(node_id, path):
                reachable = set()
                stack = deque([(node_id, set(path))])
                while stack:
                    current, path = stack.pop()
                    if current in path:
                        continue
                    reachable.add(current)
                    path.add(current)
                    for neighbor in sorted(graph.get(current, [])):
                        if neighbor > current and neighbor not in path:
                            stack.append((neighbor, path.copy()))
                return reachable

            reachable_blocks = {}
            for node in cfg_nodes:
                node_id = node['basic node id']
                next_nodes = node.get('next node', [])
                if not next_nodes:
                    reachable_blocks[node_id] = {node_id}
                else:
                    if any(next_node < node_id for next_node in next_nodes):
                        reachable_blocks[node_id] = {node_id}
                    else:
                        reachable_blocks[node_id] = dfs(node_id, set())
            reachable_blocks = {k: v for k, v in sorted(reachable_blocks.items())}
            reachable_blocks_list.append(reachable_blocks)
        return reachable_blocks_list

    def calculate_all_dominating_blocks_by_line(self, cdg_list):
        all_doms_list = []
        for cdg in cdg_list:
            cdg = sorted(cdg, key=lambda x: x.get('node id', 0))

            def calculate_dominating_blocks_by_line(line_number):
                target_block = next((block for block in cdg if line_number in block.get('line', [])), None)
                if not target_block:
                    return []
                previous_nodes = target_block.get('previous node', [])
                if not previous_nodes:
                    return []
                prev_node_id = previous_nodes[0]['id']
                prev_node = next((block for block in cdg if block['node id'] == prev_node_id), None)
                if len(prev_node['next node']) == 1 and prev_node['next node'][0]['id'] == target_block['node id']:
                    return [target_block]

                def dfs(node_id, visited):
                    if node_id in visited:
                        return
                    visited.add(node_id)
                    current_block = next((block for block in cdg if block['node id'] == node_id), None)
                    if current_block:
                        for next_node in sorted(current_block.get('next node', []), key=lambda x: x['id']):
                            dfs(next_node['id'], visited)

                visited_blocks = set()
                for next_node in sorted(prev_node.get('next node', []), key=lambda x: x['id']):
                    dfs(next_node['id'], visited_blocks)
                visited_blocks.add(target_block['node id'])
                return [block for block in cdg if block['node id'] in visited_blocks]

            all_doms = {}
            for block in cdg:
                for line in block.get('line', []):
                    dominating_blocks = calculate_dominating_blocks_by_line(line)
                    all_doms[line] = sorted(set(line for block in dominating_blocks for line in block.get('line', [])))
            all_doms = {k: v for k, v in sorted(all_doms.items())}
            all_doms_list.append(all_doms)
            print("dommm", all_doms)
        return all_doms_list

    def map_lines_to_basic_blocks(self, cfg_list):
        line_to_basic_block_list = []
        basic_block_to_lines_list = []
        for cfg_nodes in cfg_list:
            cfg_nodes = sorted(cfg_nodes, key=lambda x: x.get('basic node id', 0))
            line_to_basic_block = {}
            basic_block_to_lines = {}
            for node in cfg_nodes:
                basic_block_id = node['basic node id']
                lines = node['line']
                for line in lines:
                    line_to_basic_block[int(line)] = basic_block_id
                basic_block_to_lines[basic_block_id] = set(map(int, lines))
            line_to_basic_block_list.append({k: v for k, v in sorted(line_to_basic_block.items())})
            basic_block_to_lines_list.append({k: sorted(v) for k, v in sorted(basic_block_to_lines.items())})
        return line_to_basic_block_list, basic_block_to_lines_list

    def calculate_reachable_blocks_by_line(self, reachable_blocks_list, line_to_basic_block_list,
                                           basic_block_to_lines_list):
        reachable_blocks_by_line_list = []
        for reachable_blocks, line_to_basic_block, basic_block_to_lines in zip(reachable_blocks_list,
                                                                               line_to_basic_block_list,
                                                                               basic_block_to_lines_list):
            reachable_blocks_by_line = {}
            for line, basic_block_id in sorted(line_to_basic_block.items()):
                reachable_basic_blocks = reachable_blocks.get(basic_block_id, set())
                reachable_lines = set()
                for block_id in sorted(reachable_basic_blocks):
                    reachable_lines.update(basic_block_to_lines.get(block_id, set()))
                reachable_blocks_by_line[line] = sorted(reachable_lines)
            reachable_blocks_by_line_list.append({k: v for k, v in sorted(reachable_blocks_by_line.items())})
        return reachable_blocks_by_line_list

    def format_reachable_blocks_by_line_output(self, reachable_blocks_by_line_list):
        formatted_output_list = []
        for reachable_blocks_by_line in reachable_blocks_by_line_list:
            formatted_output = []
            for line, reachable_lines in sorted(reachable_blocks_by_line.items()):
                formatted_output.append(f"R(L{line}): {reachable_lines}")
            formatted_output_list.append(formatted_output)
        return formatted_output_list

    def convert_dominating_blocks_to_basic_blocks(self, dominating_blocks_by_line_list, line_to_basic_block_list):
        dominating_blocks_by_basic_block_list = []
        for dominating_blocks_by_line, line_to_basic_block in zip(dominating_blocks_by_line_list,
                                                                  line_to_basic_block_list):
            dominating_blocks_by_basic_block = {}
            for line, dominating_lines in sorted(dominating_blocks_by_line.items()):
                basic_block_ids = [block for l, block in line_to_basic_block.items() if l == line]
                if not basic_block_ids:
                    print(f"⚠️ Warning: No basic block found for line {line}")
                    continue
                dominating_basic_blocks = set()
                for dominating_line in sorted(dominating_lines):
                    blocks = [block for l, block in line_to_basic_block.items() if l == dominating_line]
                    if not blocks:
                        print(f"⚠️ Warning: No basic block found for dominating line {dominating_line}")
                    else:
                        dominating_basic_blocks.update(blocks)
                for block_id in sorted(basic_block_ids):
                    dominating_blocks_by_basic_block[block_id] = sorted(dominating_basic_blocks)
            dominating_blocks_by_basic_block_list.append(
                {k: v for k, v in sorted(dominating_blocks_by_basic_block.items())})
        return dominating_blocks_by_basic_block_list

    def format_dominating_blocks_output(self, dominating_blocks_by_basic_block_list):
        formatted_output_list = []
        for dominating_blocks_by_basic_block in dominating_blocks_by_basic_block_list:
            formatted_output = []
            for basic_block_id, dominating_basic_blocks in sorted(
                    dominating_blocks_by_basic_block.items()):
                formatted_output.append(f"D(B{basic_block_id}): {dominating_basic_blocks}")
            formatted_output_list.append(formatted_output)
        return formatted_output_list

    def format_dominating_blocks_by_line_output(self, dominating_blocks_by_line_list):
        formatted_output_list = []
        for dominating_blocks_by_line in dominating_blocks_by_line_list:
            formatted_output = []
            for line, dominating_lines in sorted(dominating_blocks_by_line.items()):
                formatted_output.append(f"D(L{line}): {dominating_lines}")
            formatted_output_list.append(formatted_output)
        return formatted_output_list

    def calculate_boundary_blocks(self, cfg_list, reachable_blocks_list, dominating_blocks_list):
        boundary_blocks_list = []
        for cfg_nodes, reachable_blocks, dominating_blocks in zip(cfg_list, reachable_blocks_list,
                                                                  dominating_blocks_list):
            intersection_results = {
                block_id: reachable_blocks & set(dominating_blocks.get(block_id, set()))
                for block_id, reachable_blocks in sorted(reachable_blocks.items())
                if block_id in dominating_blocks
            }
            line_to_basic_node = {
                int(line): node['basic node id']
                for node in sorted(cfg_nodes, key=lambda x: x.get('basic node id', 0))
                for line in node['line']
            }
            line_boundary_blocks = {line: [] for line in sorted(line_to_basic_node.keys())}
            for line, basic_node_id in sorted(line_to_basic_node.items()):
                for block_id, intersection in sorted(intersection_results.items()):
                    if basic_node_id in intersection:
                        line_boundary_blocks[line].append(block_id)
            line_boundary_blocks = {k: sorted(v) for k, v in sorted(line_boundary_blocks.items())}
            boundary_blocks_list.append(line_boundary_blocks)
        return boundary_blocks_list

    def calculate_reachables_for_boundary_blocks(self, boundary_blocks_list, reachable_blocks_list):
        line_reachable_blocks_list = []
        for boundary_blocks, reachable_blocks in zip(boundary_blocks_list, reachable_blocks_list):
            line_reachable_blocks = {}
            for line, boundary_blocks_list in sorted(boundary_blocks.items()):
                line_reachable_blocks[line] = {
                    block: sorted(reachable_blocks.get(block, set()))
                    for block in sorted(boundary_blocks_list)
                }
            line_reachable_blocks_list.append({k: v for k, v in sorted(line_reachable_blocks.items())})
        return line_reachable_blocks_list

    def get_lines_for_reachable_blocks(self, cfg_list, reachable_blocks_for_boundary_list):
        lines_for_reachable_blocks_list = []
        for cfg_nodes, reachable_blocks_for_boundary in zip(cfg_list, reachable_blocks_for_boundary_list):
            block_to_lines = {
                node['basic node id']: set(map(int, node['line']))
                for node in sorted(cfg_nodes, key=lambda x: x.get('basic node id', 0))
            }
            lines_for_reachable_blocks = {}
            for line, reachable_blocks in sorted(reachable_blocks_for_boundary.items()):
                lines_for_reachable_blocks[line] = {
                    block: sorted({line for block_id in reachable_blocks for line in block_to_lines.get(block_id, [])})
                    for block, reachable_blocks in sorted(reachable_blocks.items())
                }
            lines_for_reachable_blocks_list.append({k: v for k, v in sorted(lines_for_reachable_blocks.items())})
        return lines_for_reachable_blocks_list

    def compute_common_slicing(self, dict_1, dict_2):
        dict_2_flat = {}
        for item in dict_2:
            dict_2_flat.update(item)
        result = {}
        for key in sorted(dict_1.keys()):
            if key not in dict_2_flat:
                continue
            slicing_aggregate = set()
            duplicate_aggregate = set()
            for var_data in [dict_1[key][v] for v in sorted(dict_1[key].keys())]:
                slicing_aggregate.update(*var_data.get('main_slicing', []))
                duplicate_aggregate.update(var_data.get('duplicate_lines', []))
            if not slicing_aggregate and not duplicate_aggregate:
                continue
            matched_blocks = []
            for block, lines in sorted(dict_2_flat[key].items()):
                lines_set = set(lines)
                common_slicing = slicing_aggregate & lines_set
                common_duplicates = duplicate_aggregate & lines_set
                if common_slicing or common_duplicates:
                    matched_blocks.append({
                        f"B{block}": {
                            "main_slicing": sorted(common_slicing),
                            "duplicate_lines": sorted(common_duplicates)
                        }
                    })
            if matched_blocks:
                matched_blocks.sort(key=lambda x: int(next(iter(x))[1:]))
                result[key] = matched_blocks
        result = {k: v for k, v in sorted(result.items())}
        return result

    def adjust_slicing_with_braces(self, slicing_data, blocks, return_lines):
        brace_pairs = {block['start_line']: block['end_line'] for block in blocks}
        for key, block_list in sorted(slicing_data.items()):
            for block_data in block_list:
                for block_id, values in block_data.items():
                    updated_main_slicing = set(values['main_slicing']) - return_lines
                    updated_duplicate_lines = set(values['duplicate_lines']) - return_lines
                    for line in sorted(updated_main_slicing):
                        if line in brace_pairs:
                            updated_main_slicing.add(brace_pairs[line])
                    values['main_slicing'] = sorted(updated_main_slicing)
                    for line in sorted(updated_duplicate_lines):
                        if line in brace_pairs:
                            updated_duplicate_lines.add(brace_pairs[line])
                    values['duplicate_lines'] = sorted(updated_duplicate_lines)
        return slicing_data

    def detect_high_overlap_duplicates(self, all_functions_results, threshold=0.75):
        high_overlap = set()
        for func in all_functions_results:
            func_name = func.get("function")
            slicing_result = func.get("slicing_result", {})
            output_duplicates = []
            for line, blocks in slicing_result.items():
                dups = set()
                for block in blocks:
                    for _, block_data in block.items():
                        dups.update(block_data.get("duplicate_lines", []))
                if dups:
                    output_duplicates.append(dups)
            if len(output_duplicates) < 2:
                continue
            found = False
            for i in range(len(output_duplicates)):
                for j in range(i + 1, len(output_duplicates)):
                    s1, s2 = output_duplicates[i], output_duplicates[j]
                    union = s1 | s2
                    if not union:
                        continue
                    overlap_ratio = len(s1 & s2) / len(union)
                    if overlap_ratio > threshold:
                        high_overlap.add(func_name)
                        found = True
                        break
                if found:
                    break
        return sorted(high_overlap)

    def select_random_block(self, all_functions_results):
        selected_result = []
        for func in all_functions_results:
            func_name = func["function"]
            slicing_result = func.get("slicing_result", {})
            valid_blocks = []
            for line, blocks in slicing_result.items():
                for block in blocks:
                    for _, block_data in block.items():
                        dups = block_data.get("duplicate_lines", [])
                        slicing = block_data.get("main_slicing", [])
                        if dups and slicing and dups != slicing:
                            valid_blocks.append(block_data)
            if valid_blocks:
                chosen_block = random.choice(valid_blocks)
                selected_result.append({
                    "function": func_name,
                    "selected_block": chosen_block
                })
        return selected_result

    class MethodTracker(JavaParserListener):
        def __init__(self):
            self.methods = {}

        def get_type_from_context(self, ctx):
            """Extracts the type from a given context (e.g., unannType)."""
            if not ctx:
                return "void"
            type_text = ctx.getText()
            return type_text

        def get_method_signature(self, ctx: JavaParser.MethodDeclarationContext) -> str:
            method_name = ctx.methodHeader().methodDeclarator().Identifier().getText()
            parameters = []
            if ctx.methodHeader().methodDeclarator().formalParameterList():
                for param in ctx.methodHeader().methodDeclarator().formalParameterList().formalParameter():
                    param_type = self.get_type_from_context(param.unannType())
                    param_name = param.variableDeclaratorId().Identifier().getText()
                    parameters.append(f"{param_type} {param_name}")
            return f"{method_name}({', '.join(parameters)})"

        def enterMethodDeclaration(self, ctx):
            method_signature = self.get_method_signature(ctx)
            start_line = ctx.start.line
            self.methods[method_signature] = start_line

        def get_methods(self):
            return self.methods

    def track_methods_in_file(self, file_path):
        input_stream = FileStream(file_path, encoding='utf-8')
        lexer = JavaLexer(input_stream)
        stream = CommonTokenStream(lexer)
        parser = JavaParser(stream)
        tree = parser.compilationUnit()
        method_tracker = self.MethodTracker()
        walker = ParseTreeWalker()
        walker.walk(method_tracker, tree)
        return method_tracker.get_methods()

    def main(self, file_path):
        os.environ["PYTHONHASHSEED"] = "0"
        with open(file_path, "r", encoding="utf-8") as f:
            src = f.read()
        with open(file_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(src)

        cfg_list = main_cfg(file_path)
        cdg_list = main_cdg(file_path, CDGExtractorVisitor())
        all_functions_results = []

        cfg_list = sorted(cfg_list, key=lambda x: x[0].get('function name', '') if x else '')
        cdg_list = sorted(cdg_list, key=lambda x: x[0].get('function name', '') if x else '')

        method_starts = self.track_methods_in_file(file_path)

        for func_index, (cfg_nodes, cdg_nodes) in enumerate(zip(cfg_list, cdg_list)):
            func_name = cfg_nodes[0].get("function name", f"Function_{func_index}")
            print("=" * 100)
            print(f"🔹 Analyzing function: {func_name}")
            print("=" * 100)

            reachable_blocks_list = self.find_reachable_blocks([cfg_nodes])
            line_to_basic_block_list, basic_block_to_lines_list = self.map_lines_to_basic_blocks([cfg_nodes])
            reachable_blocks_by_line_list = self.calculate_reachable_blocks_by_line(
                reachable_blocks_list, line_to_basic_block_list, basic_block_to_lines_list
            )
            all_dominating_blocks_by_line_list = self.calculate_all_dominating_blocks_by_line([cdg_nodes])
            dominating_blocks_by_basic_block_list = self.convert_dominating_blocks_to_basic_blocks(
                all_dominating_blocks_by_line_list, line_to_basic_block_list
            )
            boundary_blocks_list = self.calculate_boundary_blocks(
                [cfg_nodes], reachable_blocks_list, dominating_blocks_by_basic_block_list
            )
            reachable_blocks_for_boundary_list = self.calculate_reachables_for_boundary_blocks(
                boundary_blocks_list, reachable_blocks_list
            )
            lines_for_reachable_blocks_list = self.get_lines_for_reachable_blocks(
                [cfg_nodes], reachable_blocks_for_boundary_list
            )
            filtered_used_variables_dict = output_main(file_path)
            slicing_data = back_main(file_path, filtered_used_variables_dict)
            output = self.compute_common_slicing(slicing_data, lines_for_reachable_blocks_list)
            blocks, return_lines = self.track_blocks_in_file(file_path)
            print(f"Return statement lines found: {sorted(return_lines)}")
            adjusted_output = self.adjust_slicing_with_braces(output, blocks, return_lines)
            function_result = {
                "function": func_name,
                "slicing_result": {k: v for k, v in sorted(adjusted_output.items())}
            }
            all_functions_results.append(function_result)

            for key, value in sorted(adjusted_output.items()):
                print(f"Key: {key}")
                for item in value:
                    for sub_key, sub_value in sorted(item.items()):
                        print(f"  {sub_key}:")
                        print(f"    main_slicing: {sub_value['main_slicing']}")
                        print(f"    duplicate_lines: {sub_value['duplicate_lines']}")

        all_functions_results = sorted(all_functions_results, key=lambda x: x['function'])
        print("all_functions_results (sorted):", json.dumps(all_functions_results, indent=2, sort_keys=True))

        high_overlap_methods = self.detect_high_overlap_duplicates(all_functions_results, threshold=0.75)
        print("High overlapped methods (duplicate_lines only):", high_overlap_methods)

        if high_overlap_methods:
            high_set = set(high_overlap_methods)
            all_functions_results = [f for f in all_functions_results if f.get("function") not in high_set]
            all_functions_results = sorted(all_functions_results, key=lambda x: x['function'])
            print("all_functions_results (sorted):", json.dumps(all_functions_results, indent=2, sort_keys=True))
        else:
            print("all_functions_results (sorted):", json.dumps(all_functions_results, indent=2, sort_keys=True))

        selected_result = self.select_random_block(all_functions_results)
        print("selected_result:", json.dumps(selected_result, indent=2, sort_keys=True))

        # حالا خطوط نسبی را محاسبه و به صورت JSON چاپ کن
        relative_result = []
        for item in sorted(selected_result, key=lambda x: x['function']):
            func_name = item["function"]
            matched = False
            method_start = 1
            if func_name in method_starts:
                method_start = method_starts[func_name]
                matched = True
            else:
                for signature, start_line in method_starts.items():
                    if signature.startswith(func_name + "("):
                        method_start = start_line
                        matched = True
                        break
            if not matched:
                print(f"⚠️ Warning: Function '{func_name}' not found in method_starts. Assuming start line = 1.")

            selected_block = item["selected_block"]
            relative_main_slicing = [line - method_start + 1 for line in selected_block["main_slicing"]]
            relative_duplicate_lines = [line - method_start + 1 for line in selected_block["duplicate_lines"]]
            relative_result.append({
                "function": func_name,
                "selected_block": {
                    "main_slicing": sorted(relative_main_slicing),
                    "duplicate_lines": sorted(relative_duplicate_lines)
                }
            })

        print("relative_result:", json.dumps(relative_result, indent=2, sort_keys=True))
        return relative_result


if __name__ == "__main__":
    file_path = "F:\\CodART\\codart\\cfg_generator\\test\\f.java"
    slicer = ProgramSlicer()
    slicer.main(file_path)