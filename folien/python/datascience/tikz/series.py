
def series_to_tikz( series, column_width=1.0, show_index=True, file=None, name=None ):


	x_scale = column_width
	index_width = x_scale
	y_scale = 0.75
	out = ""

	grid_color = "black!50"
	header_bg = "blau1"
	header_bg = "white"

	if show_index:
		out = out + "\\begin{{scope}}[shift={{({},0)}}]\n".format( - 0.25)
#		out = out + "\\fill[blau1!40] (0,0) rectangle ({},{});\n".format( x_scale * 0.5, -y_scale)
		out = out + "\\draw[{},xscale={},yscale={}] (-1,-1) grid (0,{});\n".format( grid_color, x_scale * 0.5, y_scale, -series.shape[0] - 1)
#		out = out + "\\node[scale=0.75] at ({},{}) {{ index }};\n".format( 0.5, - y_scale * 0.5)
		out = out + "\\end{scope}"

#	out = out + "\\fill[{}] (0,0) rectangle ({},{});\n".format( header_bg, x_scale * 1, y_scale * -1)
#	out = out + "\\node[scale=0.75] at ({},{}) {{ {} }};\n".format( x_scale * 1.0 * 0.5, y_scale * -0.5, "value")
	out = out + "\\draw[{},xscale={},yscale={}] (0,-1) grid ({},{});\n".format( grid_color, x_scale, y_scale, 1, -series.shape[0] - 1)

	x = 0.5
	y = -0.5
#	for col in cols:
#		out = out + "\\node[scale=0.75] at ({},{}) {{ {} }};\n".format(x_scale * x, y_scale * y, col.replace( "_", "\\_" ) )
#		x += 1.0
	y -= 1.0

	for index,value in series.items():
		x = 0.5
		if show_index:
			out = out + "\\node[scale=0.75] at ({},{}) {{ {} }};\n".format( -0.5, y_scale * y, index)
			
		if name is not None:
			ptr = "(" + name + "" + str(index) + ")"
		else:
			ptr = ""
		out = out + "\\node[scale=0.75] {} at ({},{}) {{\\textbf{{{}}}}};\n".format( ptr, x_scale * x, y_scale * y, value)
		x += 1.0
		y -= 1.0

	if file is not None:
		f = open(file, "w")
		print("% Writing Tikz code to {}".format(file))
		print(out, file=f)
		f.close()
	return out
