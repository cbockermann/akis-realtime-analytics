import math
import sys


def _min_max(df, x=None, y=None):
	x_min = 0
	x_max = 0
	y_min = 0
	y_max = 0

	for index,row in df.iterrows():

		x_val = row.get(x)
		y_val = row.get(y)
		if index < 1:
			y_min = y_val
			x_min = x_val

		x_max = max(x_max,x_val)
		x_min = min(x_min,x_val)
		y_max = max(y_max,y_val)
		y_min = min(y_min,y_val)
	return (x_min, x_max, y_min, y_max)


class Bar:

	def __init__(self):
		self.colors = {}
		pass

	def color(self, val, color):
		self.colors[val] = color

	def to_tikz(self, df, x=None, y=None, colorMap=None):
		out = "% Bar plot in tikz code\n"
		return out


class Scatter:
	
	def __init__(self):
		self.colors = {}
		pass

	def color(self, val, color):
		self.colors[val] = color
		pass


	def to_tikz( self, df, x=None, y=None, z=None, colorMap=None, x_scale=1.0, y_scale=1.0):
		out = ""

		color_map = self.colors
		if colorMap is not None:
			color_map = colorMap

		x_dim = x
		y_dim = y

		# Compute min/max values for x and y
		x_min, x_max, y_min, y_max = _min_max(df, x, y)
		print( "%  x_min = {}, x_max = {}".format( x_min, x_max ), file=sys.stderr)
		print( "%  y_min = {}, y_max = {}".format( y_min, y_max ), file=sys.stderr)

		x0 = math.floor(x_min)
		y0 = math.floor(y_min)
		xM = math.ceil(x_max)
		yM = math.ceil(y_max)
		print( "%  x0,y0 = ({},{})".format(x0, y0), file=sys.stderr)
		print( "%  xM,yM = ({},{})".format(xM, yM), file=sys.stderr)


		data = ""

		for index,row in df.iterrows():

			x_val = row.get(x_dim)
			y_val = row.get(y_dim)

			color = "black"

			if z is not None:
				color = color_map[row.get(z)]

			cmd = "\\fill[{}] ({:0.3f},{:0.3f}) circle (1pt);  % x={}, y={}\n".format(color, x_scale * (x_val), y_scale * (y_val), x_val, y_val)
#			print( "%  command = {}".format(cmd))
			data = data + cmd



		out = out + "\n\n%\n% x-axis\n%\n"
		out = out + "\\draw ({:0.3f},{:0.3f}) -- ({:0.3f},{:0.3f});\n".format( x0, y0, x_scale * xM + 0.1, y0 )
		for x in range(x0,xM+1):
			out = out + "\\draw ({},{}) -- ({},{});\n".format( x_scale * x, y_scale * y0, x_scale * x, y_scale * y0-0.1 )
			out = out + "\\node[scale=0.3,anchor=north] at ({:0.3f},{:0.3f}) {{\\color{{black!40}} {:0.0f} }};\n".format( x_scale * x, y_scale*y0-0.1, x)

		out = out + "\\node[scale=0.4,anchor=north] at ({},{}) {{ \\ttfamily {} }};".format( 0.5 * x_scale * (x0 + xM), y_scale * y0 - 0.25, x_dim.replace("_", "\\_") )

		out = out + "\n\n%\n% y-axis\n%\n"
		out = out + "\\draw ({},{}) -- ({},{});\n".format( x0, y0, x0, y_scale * yM + 0.1 )
		for y in range(y0, yM + 1):
			out = out + "\\draw ({},{}) -- ({},{});\n".format(x0, y_scale * y, x_scale * x0-0.05, y_scale * y)
			out = out + "\\node[scale=0.3,anchor=east] at ({},{}) {{\\color{{black!40}} {:0.0f} }};\n".format( x0 - 0.05, y_scale * y, y)

		out = out + "\\node[scale=0.4,anchor=south,rotate=90] at ({},{}) {{ \\ttfamily {} }};".format( x0-0.25, 0.5 * y_scale * (y0 + yM), y_dim.replace("_", "\\_") )

		out = out + "\n" + data
		return out