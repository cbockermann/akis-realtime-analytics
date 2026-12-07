import pandas as pd

df = pd.read_csv('gantt.csv',sep=';')

module = { 1: 1, 2: 1, 3:2, 4:2, 5:3}
mc = { 1: 'm1', 2: 'm2', 3: 'm3'}
x = 0
y = 0
ystep = 0.7
lastAP = None
ap_gap = 0.7
bar_height = 0.3

for i in range(49):
	if i % 3 == 0:
		print(f"\\node[anchor=south,scale=0.65] at ({i*.25},.75) {{\\color{{black!30}}\\textsf {i} }};")
		print(f"\\draw[black!20] ({i*.25},.5) -- ({i*.25},{-24*ystep});")

last_mod = None
m_start = 0

for ix,row in df.iterrows():
	ap = row['ap']
	monat = int(row['month'])
	nr = row['ms']
	text = row['text'].strip()
	text = text.replace( ",nl", ",\\newline")
	xm = monat * .25

	mod = module[ap]
	bg = mc[mod]
	tw = ""
	anchor="south west"
	if monat == 48:
		tw = ",text width=3.5cm"
		anchor="south west"

	if lastAP is not None and lastAP != ap:
		y = y - ap_gap
		x = 0
		print(f"\\fill[{bg}] ({x},{y+0.5*bar_height}) rectangle ({xm},{y-0.5*bar_height});")
		print(f"\\node[rectangle,fill=white,anchor={anchor},inner sep=0.25ex,align=left,minimum width=3cm,scale=0.7] at ({xm},{y+0.5*bar_height}) {{\\textsf{{M{nr} {text}}}}};")
	else:
		if monat > 0 and lastAP is not None:
			print(f"\\draw[{bg}] ({x},{y+ystep+0.5*bar_height}) -- ({x},{y-0.5*bar_height});")
			# print(f"\\node[anchor=south west,inner sep=0ex,align=left,text width=3.5cm,scale=0.5] at ({x},{y+ystep+0.5*bar_height}) {{\\textsf{{M{nr}  {text}  }}}};")

		print(f"\\node[rectangle,fill=white,anchor={anchor},inner sep=0.25ex,align=left{tw},minimum width=3cm,scale=0.75] at ({xm},{y+0.5*bar_height}) {{\\textsf{{M{nr} {text}}}}};")
		print(f"\\fill[{bg}] ({x},{y+0.5*bar_height}) rectangle ({xm},{y-0.5*bar_height});")

	if x == 0:
		print(f"\\node[scale=0.75,opacity=0.75] at (-.5,{y}) {{\\textbf{{\\textsf{{\\color{{{bg}}} AP{ap}}}}}}};")

	x = xm
	y = y - ystep
	lastAP = ap

	# if last_mod is not None and last_mod != mod:
		# print(f"\\node[rotate=90] at (-2,{0.5*(y - m_start)}) {{ Module {last_mod} }};")

	if last_mod != mod:
		if last_mod is not None:
			yp = y + ap_gap + ystep + .125
			# print(f"\\node at (-2,{yp}) {{ {yp}}};")
			print(f"\\draw[black!30,dashed] (-1.5,{y+ap_gap+ystep+.125}) -- ({52*.25},{y+ap_gap+ystep+.125}); ")
		last_mod = mod
		m_start = y