from .plot import Scatter

from .dataframe import df_to_tikz
from .series import series_to_tikz
import random


def plot_iris(df, file=None, label='species', x='sepal_width', y='sepal_length', colors={'versicolor': 'blau', 'virginica': 'grau', 'setosa': 'rot'}, circle_size="1pt"):

	s = ""
	jitterx,jittery = (random.random(), random.random())

	min_x, min_y, max_x, max_y = df[x].min(), df[y].min(), df[x].max(), df[y].max()
	print(f"% min_x = {min_x}, max_x = {max_x}")
	print(f"% min_y = {min_y}, max_y = {max_y}")

	classes = {}

	for px, py, clazz in zip(df[x], df[y], df[label]):
		jitter = 0.05
		jitterx,jittery = (random.uniform(-jitter, jitter), random.uniform(-jitter,jitter))
		jitterx,jittery = 0,0

#	for index, row in df.iterrows(): 
#		px = row.get(x)
#		py = row.get(y)
#
#		clazz = row.get(label)
		color = colors[clazz]
		classes[clazz] = color
		crossLen = 0.0325
		cx = px + jitterx
		cy = py + jittery
		if color == 'rot':
			s = s + "\\draw[draw={},fill={}] ({},{}) -- ({},{});\n".format(color, color, cx - crossLen, cy, cx + crossLen, cy)
			s = s + "\\draw[draw={},fill={}] ({},{}) -- ({},{});\n".format(color, color, cx, cy - crossLen, cx, cy + crossLen)
#			s = s + "\\draw[draw=" + color + "] (" + str(px+jitterx) + "," + str(py+jittery) + f") circle ({circle_size});\n"
		else:
			s = s + f"\\draw[draw={color},fill={color}] ({cx},{cy}) circle ({circle_size});\n"

	print("% We've found {} classes: {}".format(len(classes), classes))


	x0 = min_x - 0.5
	xM = max_x + 1.5
	y0 = min_y - 0.5
	yM = max_y + 1.5

	tx = 50
	while tx <= 100:
		s = s + f"\\draw[black!60] ({tx},{y0}) -- ({tx},{y0-1});\n"
		s = s + f"\\node[anchor=north,scale=0.5] at ({tx},{y0-1.5}) {{ {tx} }};\n"
		tx = tx + 10

	ty = 40
	while ty <= 90:
		s = s + f"\\draw[black!60] ({x0},{ty}) -- ({x0-1},{ty});\n"
		s = s + f"\\node[anchor=east,scale=0.5] at ({x0-1.5},{ty}) {{ {ty}}};\n"
		ty = ty + 10

#	s = s + f"\\draw[black!60,->,>=triangle 45] ({x0},{y0}) -- ({x0},{yM});\n"
#	s = s + f"\\draw[black!60,->,>=triangle 45] ({x0},{y0}) -- ({xM},{y0});\n"
	s = s + f"\\draw[black!60] ({x0},{y0}) rectangle ({xM}, {yM});\n"

	x_label = x.replace( "_", "\\_")
	x_label_x = (x0 + xM) * 0.5
	x_label_y = y0 - 2.2

	y_label = y.replace( "_", "\\_")
	y_label_x = x0 - 2.2
	y_label_y = (yM + y0) * 0.5

	s = s + f"\\node[scale=0.65] at ({x_label_x},{x_label_y}) {{\\ttfamily {x_label}}};\n"
	s = s + f"\\node[scale=0.65,rotate=90] at ({y_label_x},{y_label_y}) {{\\ttfamily {y_label}}};\n"

	if file is not None:
		f = open(file, "w")
		print(s, file=f)
		f.close()


	lx = 0.5 * (x0 + xM)
	ly = y0 - 0.5

	s = s + f"\\node at ({lx},{ly-4}) {{\n"
	s = s + "\\begin{tikzpicture}\n"

	x = 0
	for clazz in classes.keys():
		col = classes[clazz]
		s = s + "\\fill[{}] ({},{}) rectangle ({},{});\n".format( col, x - 0.05, -0.1, x + 0.1, 0.05)
		s = s + "\\node[scale=0.5,anchor=west] at ({},0) {{ {} }};\n".format( x + 0.125, clazz.replace( "_", "\\_") )
		x = x + 1

	s = s + "\\end{tikzpicture}\n"
	s = s + "};\n"

	return s
