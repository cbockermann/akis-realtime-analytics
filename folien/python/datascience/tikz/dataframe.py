def df_to_tikz( df, columns=None, column_width=2.0, show_index=True, file=None, index_width=0.5):

	cols = df.columns
	if columns is not None:
		cols = columns

	x_scale = column_width
	index_width = x_scale
	y_scale = 0.75
	out = ""

	grid_color = "black!50"
	header_bg = "blau2"

	index_shift = "{{({},0)}}".format( -0.125 * index_width)

	if show_index:
		out = out + "\\begin{{scope}}[shift={}]\n".format(index_shift)
#		out = out + "\\fill[blau1!40] (0,0) rectangle ({},{});\n".format( x_scale * 0.5, -y_scale)
		out = out + "\\draw[{},xscale={},yscale={}] (-1,-1) grid (0,{});\n".format( grid_color, index_width, y_scale, -df.shape[0] - 1)
#		out = out + "\\node[scale=0.75] at ({},{}) {{ index }};\n".format( 0.5, - y_scale * 0.5)
		out = out + "\\end{scope}"

	out = out + "\\fill[{}] (0,0) rectangle ({},{});\n".format( header_bg, x_scale * len(cols), y_scale * -1)
	out = out + "\\draw[{},xscale={},yscale={}] (0,0) grid ({},{});\n".format( grid_color, x_scale, y_scale, len(cols), -df.shape[0] - 1)

	x = 0.5
	y = -0.5
	for col in cols:
		out = out + "\\node[scale=0.75] at ({},{}) {{ {} }};\n".format(x_scale * x, y_scale * y, str(col).replace( "_", "\\_" ) )
		x += 1.0
	y -= 1.0

	for index,row in df.iterrows():
		x = 0.5
		if show_index:
			out = out + "%% adding index cell\n"
			out = out + "\\node[scale=0.75,shift={}] at ({},{}) {{ {} }};\n".format(index_shift, -0.5 *index_width, y_scale * y, index)
			
		for col in cols:
			out = out + "%% adding inner cell\n"
			val = row.get(col)
			if is_integer(val):
				val = str(int(row.get(col)))
			else:
				try:
					val = "{:0.3f}".format(row.get(col))
				except:
					val = str(row.get(col))
			out = out + "\\node[scale=0.75] at ({},{}) {{\\textbf{{{}}}}};\n".format( x_scale * x, y_scale * y, val)
			x += 1.0
		y -= 1.0

	if file is not None:
		f = open(file, "w")
		print("% Writing Tikz code to {}".format(file))
		print(out, file=f)
		f.close()
	return out


def is_integer(n):
    try:
        float(n)
    except ValueError:
        return False
    else:
        return float(n).is_integer()
#
# An experimental version of df_to_tikz
#
def df_to_tikz2( df, columns=None, column_width=2.0, show_index=True, file=None, index_width=None):

	cols = df.columns
	if columns is not None:
		cols = columns

	x_scale = column_width
#	index_width = x_scale
	_index_width = column_width
	if index_width is not None:
		_index_width = index_width
	y_scale = 0.75
	out = ""

	grid_color = "black!50"
	header_bg = "blau2"

	if show_index:
		out = out + "\\begin{{scope}}[shift={{({},0)}}]\n".format( - 0.25)
#		out = out + "\\fill[blau1!40] (0,0) rectangle ({},{});\n".format( x_scale * 0.5, -y_scale)
		out = out + "\\draw[{},xscale={},yscale={}] (-1,-1) grid (0,{});\n".format( grid_color, _index_width, y_scale, -df.shape[0] - 1)
#		out = out + "\\node[scale=0.75] at ({},{}) {{ index }};\n".format( 0.5, - y_scale * 0.5)
		out = out + "\\end{scope}"

	out = out + "\\fill[{}] (0,0) rectangle ({},{});\n".format( header_bg, x_scale * len(cols), y_scale * -1)
	out = out + "\\draw[{},xscale={},yscale={}] (0,0) grid ({},{});\n".format( grid_color, x_scale, y_scale, len(cols), -df.shape[0] - 1)

	x = 0.5
	y = -0.5
	for col in cols:
		out = out + "\\node[scale=0.75] at ({},{}) {{ {} }};\n".format(x_scale * x, y_scale * y, col.replace( "_", "\\_" ) )
		x += 1.0
	y -= 1.0

	for index,row in df.iterrows():
		x = 0.5
		if show_index:
			out = out + "%% adding index cell\n"
			out = out + "\\node[scale=0.75] at ({},{}) {{ {} }};\n".format( -0.5 * _index_width - 0.25, y_scale * y, str(index).replace("%", "\\%").replace( "_", "\\_"))
			
		for col in cols:
			out = out + "%% adding inner cell\n"
			val = row.get(col)
			if isinstance(val, float):
				val = "{:.2f}".format(val)
			out = out + "\\node[scale=0.75] at ({},{}) {{\\textbf{{{}}}}};\n".format( x_scale * x, y_scale * y, val)
			x += 1.0
		y -= 1.0

	if file is not None:
		f = open(file, "w")
		print("% Writing Tikz code to {}".format(file))
		print(out, file=f)
		f.close()
	return out