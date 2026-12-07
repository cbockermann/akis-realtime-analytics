import datascience
from datascience.tikz import plot_iris
import pandas as pd

import sklearn as sk
from sklearn import tree
import numpy as np

URL = "https://datascience.hs-bochum.de/datenfabrik/camera/4/data.csv"
cm = { 'fussball': 'gray', 'gold': 'orange'}

print(f"% Reading data from {URL}")
iris = pd.read_csv(URL)
#print(iris)
df = iris[(iris['label'] == 'fussball') | (iris['label'] == 'gold')]
df = df[df.R < 120]
#df['petal_width'] =df['petal_width'] * 1.75
#df['petal_length'] = df['petal_length'] * 1.75


tex = plot_iris(df, file="graphics/plot_fussball_gold.tex", colors=cm, x='R', y='G', label='label', circle_size="15pt")
print(tex)


##
##
##
##
##
def tree_to_tikz(m, file=None, features=None):
	tikz = ""
	n_nodes = m.tree_.node_count
	feature = m.tree_.feature
	threshold = m.tree_.threshold
	children_left = m.tree_.children_left
	children_right = m.tree_.children_right
	n_node_samples = np.zeros(shape=n_nodes, dtype=np.int64)
	node_depth = np.zeros(shape=n_nodes, dtype=np.int64)
	is_leaves = np.zeros(shape=n_nodes, dtype=bool)
	stack = [(0, -1)]  # seed is the root node id and its parent depth

	while len(stack) > 0:
		node_id, parent_depth = stack.pop()
		node_depth[node_id] = parent_depth + 1
		n_node_samples[node_id] = m.tree_.n_node_samples[node_id]

	# If we have a test node
		if (children_left[node_id] != children_right[node_id]):
			stack.append((children_left[node_id], parent_depth + 1))
			stack.append((children_right[node_id], parent_depth + 1))
		else:
			is_leaves[node_id] = True

	tikz = tikz + (f"% The binary tree structure has {n_nodes} nodes and has the following tree structure:\n")

	last_level = 0

	for i in range(n_nodes):
		level = node_depth[i]
		samples = n_node_samples[i]
		prefix = node_depth[i] * "\t"
		if level > 0:
			tikz = tikz + (f"{prefix}child {{\n")
		if is_leaves[i]:
			tikz = tikz + f"{prefix}\tnode[leaf, level {level}] {{ Beispiele: {samples} }}\n"
			tikz = tikz + f"{prefix}}}\n"
		else:

			prefix = node_depth[i] * "\t"
			depth = node_depth[i]
			feat = feature[i]
			if features is not None and feat < len(features):
				feat = features[feat].replace( "_", "\\_")

			left = children_left[i]
			thresh = "{:.2f}".format(threshold[i])
			right = children_right[i]

			tikz = tikz + (f"%{prefix}node={i} test node: go to node {left} if X[:, {feat}] <= {thresh} else to node {right}\n")
			if level < 1:
				tikz = tikz + (f"{prefix}\\node[decision] {{ \\textbf{{\\ttfamily{{{feat} <= {thresh}}}}}\\\\Beispiele: {samples} }}\n")
			else:
				tikz = tikz + f"{prefix}\tnode[decision, level {level}] {{ \\textbf{{\\ttfamily{{{feat} <= {thresh}}}}}\\\\Beispiele: {samples} }}\n"

			last_level = level
              # % (node_depth[i] * "\t",
              #    i,
              #    children_left[i],
              #    feature[i],
              #    threshold[i],
              #    children_right[i],
              #    node_depth[i]
              #    ))
#		tikz = tikz + f"{prefix}}}\n"

	tikz = tikz + "\n"


	if file is not None:
		f = open(file, "w")
		print( "% writing tikz-tree to {file}\n")
		print(tikz, file=f)
		f.close()

	return tikz

#X = df[ [c for c in df.columns if c != 'label'] ]
#y = df['label']

#m = tree.DecisionTreeClassifier(max_depth=3)
#m.fit(X,y)

#tree_to_tikz(m, file="slides/051_Klassifikation_Trees/graphics/iris-tree.tex", features=X.columns.values)
