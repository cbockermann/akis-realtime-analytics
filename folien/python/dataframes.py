import pandas as pd
from pandas import DataFrame, Series


def cell(x, y, height=0.75, width=2.0, value="", background=""):
    s = ""
    s = s + f"\\draw[{background}] ({x},{y}) rectangle ({x+width},{y-height});\n"
    s = s + f"\\node[scale=0.85] at ({x+0.5*width},{y-0.5*height}) {{ {value} }};\n"
    return s


def to_tikz(df, width=1.5, widths={}, file=None, index=True, index_width=1, header=True):
    output = ""
    height = 0.75
    ws = widths
    ws.setdefault(width)
    x = 0
    y = 0
    if header:
        for col in df.columns:
            col_width = ws.get(col, width)
            output = output + (cell(x, y, width=col_width, value=col, background="fill=blau2"))
            output = output + "\n"
            x = x + col_width
        y = y - height          

    for idx,row in df.iterrows():
        x = 0

        if index:
            output = output + (cell(x - index_width - .25,y, width=index_width,value=idx))
            output = output + "\n"

        #print(f"idx = {idx}, row = {row}")
        for (key,val) in row.items():
            col_width = ws.get(key, width)
            output = output + (cell(x,y, width=col_width, value=val))
            output = output + "\n"
            x = x + col_width
        y = y - height

    if file is not None:
    	print(f"% Writing tikz code to {file}")
    	f = open(file, "w")
    	f.write(output)
    	f.close()


def series_to_tikz(df, width=1.5, widths={}, file=None, index=True, index_width=1):
    output = ""
    height = 0.75
    x = 0
    y = 0

    for idx,val in df.items():
        x = 0

        if index:
            output = output + (cell(x - index_width - .25,y, width=index_width,value=idx))
            output = output + "\n"

        #print(f"idx = {idx}, row = {row}")
        col_width = width
        output = output + (cell(x,y, width=col_width, value=val))
        output = output + "\n"
        y = y - height

    if file is not None:
        print(f"% Writing tikz code to {file}")
        f = open(file, "w")
        f.write(output)
        f.close()



import datascience.tikz as ds


# iris = pd.read_csv( "https://data.hsbo.de/iris.csv")
# desc = iris.describe()

# ds.df_to_tikz( desc, file="slides/03_Pandas/graphics/iris_describe.tex")

bestellungen = pd.read_csv("https://data.hsbo.de/Bestellungen.csv")
# print(bestellungen)

orders = bestellungen[['Datum','Uhrzeit','BestellungNr','KundeNr','Betrag']]
to_tikz(orders[:5],widths={'BestellungNr': 2.5, 'KundeNr': 2.25,'Datum': 2.5, 'Uhrzeit': 2.5},index=False,file='slides/graphics/orders.tex')

cam = pd.read_csv('camera.csv')
to_tikz(cam[:8],index=False,index_width=3.5,widths={'Zeit':4},file='slides/graphics/camera.tex')

# #summe = bestellungen.drop('Uhrzeit',axis=1).sum()
# #ds.series_to_tikz(summe, column_width=5.5, file='slides/03_Pandas/graphics/bestellungen_summe.tex')


# kugeln = pd.read_csv('https://datascience.hs-bochum.de/datenfabrik/camera/4/data.csv').drop('Datum',axis=1)
# kugeln = kugeln.sample(frac=1).reset_index(drop=True)
# kugeln.to_csv('kugeln.csv',index=False)
# ds.df_to_tikz(kugeln[:5], file='slides/03_Pandas/graphics/dataframe_kugeln.tex')


# btc = pd.read_csv('https://data.hsbo.de/bitcoin.csv')
# ds.df_to_tikz(btc[:4], column_width=1.75, file='slides/03_Pandas/graphics/btc.tex')


# btc['Datum'] = pd.to_datetime(btc['Date'])
# to_tikz(btc[:4], widths={'Date': 1.75, 'Datum': 3.0}, file='slides/03_Pandas/graphics/btc_datum.tex')

# btc['Jahr'] = btc['Datum'].dt.year
# btc['Wochentag'] = btc['Datum'].dt.day_of_week
# to_tikz(btc[:4], width=1.25, widths={'Wochentag': 1.5, 'Date': 1.75, 'Datum': 2.8}, file='slides/03_Pandas/graphics/btc_datum_erweitert.tex')

# kunden_widths = widths={'KundeNr': 2, 'Altersgruppe': 2.5, 'Kundengruppe': 2.5 }
# kunden = pd.read_csv('data/kunden.csv')
# kunden.columns = ['KundeNr', 'Kundengruppe', 'Altersgruppe','Artikel', 'Betrag']
# to_tikz(kunden[5:9], width=1.25,widths={'KundeNr': 2, 'Altersgruppe': 2.5, 'Kundengruppe': 2.5 },file='slides/03_Pandas/graphics/kunden.tex',index=False)


# to_tikz(kunden[5:9], width=1.25,widths={'KundeNr': 2, 'Altersgruppe': 2.5, 'Kundengruppe': 2.5 },file='slides/03_Pandas/graphics/kunden.tex',index=False)

# for kg in ['Student', 'KigaKind', 'Mitarbeiter']:
#     to_tikz(kunden[kunden['Kundengruppe'] == kg][:4], width=1.25, widths=kunden_widths,file=f'slides/03_Pandas/graphics/kunden_{kg}.tex',index=False)


# # to_tikz(kunden.groupby('Kundengruppe').sum(), width=1.25, widths=kunden_widths,index_width=2,file='slides/03_Pandas/graphics/kunden_gruppiert_sum.tex')

# kd = kunden[['Kundengruppe', 'Artikel', 'Betrag']]
# gruppiert = kd.groupby('Kundengruppe')
# to_tikz(gruppiert.count(), width=1.25,widths=kunden_widths,index_width=2,file='slides/03_Pandas/graphics/kunden_gruppiert_count.tex')
# to_tikz(gruppiert.mean().round(2), width=1.25,widths=kunden_widths,index_width=2,file='slides/03_Pandas/graphics/kunden_gruppiert_mean.tex')

# to_tikz(btc[['Wochentag','Open','High', 'Low', 'Close']].groupby('Wochentag').mean().round(2)[:4],width=2, widths={'Wochentag': 1.5, 'Date': 1.75, 'Datum': 2.8}, file='slides/03_Pandas/graphics/btc_datum_erweitert_groupby.tex')
# btc['Wochentag'] = btc['Wochentag'].replace({ 0: 'Mo', 1: 'Di', 2: 'Mi', 3: 'Do', 4: 'Fr', 5: 'Sa', 6: 'So'})
# to_tikz(btc[['Wochentag','Open','High', 'Low', 'Close']][:4],width=2, widths={'Wochentag': 1.5, 'Date': 1.75, 'Datum': 2.8}, file='slides/03_Pandas/graphics/btc_datum_erweitert_beautify.tex')

# to_tikz(btc[['Wochentag','Open','High', 'Low', 'Close']].groupby('Wochentag').mean().round(2),width=2, widths={'Wochentag': 1.5, 'Date': 1.75, 'Datum': 2.8}, file='slides/03_Pandas/graphics/btc_datum_erweitert_beautify_groupby.tex')



# bike = pd.read_csv('https://data.hsbo.de/bike-sales.csv')
# to_tikz(bike[:6], width=2,widths={'ID':1.25, 'Alter': 1.25, 'Einkommen': 2,'Geschlecht': 1.75,'Kinder':1.25}, index=False, file='slides/graphics/bike.tex')


# breiten = { 'Produkt': 2.25, 'Softwarekategorie': 3.5, 'Gewinn': 1.5, 'Anzahl': 1.5, 'Einkaufspreis': 2.1}

# gewinn = pd.read_csv('data/Gewinnbeispiel.csv')
# to_tikz(gewinn[:6], width=2,widths=breiten, index=False, file='slides/graphics/Gewinnbeispiel.tex')


# gewinn_sel = gewinn.loc[:, 'Einkaufspreis':'Versandart']
# to_tikz(gewinn_sel[:6], width=2,widths=breiten, index=False, file='slides/graphics/Gewinnbeispiel_selektiert.tex')


# gewinn_filtered = gewinn[gewinn['Anzahl'] < 5]
# to_tikz(gewinn_filtered[:6], width=2,widths=breiten, index=False, file='slides/graphics/Gewinnbeispiel_gefiltert.tex')


# gewinn_filter = gewinn['Anzahl'] < 5
# series_to_tikz(gewinn_filter[:6], width=2,widths=breiten, file='slides/graphics/Gewinnbeispiel_Filter.tex')

# df = gewinn[ gewinn['Versandart'] == "Download" ]
# anzahlenSeries = df.count()
# series_to_tikz(anzahlenSeries[:6], index_width=3,width=2,widths=breiten, file='slides/graphics/anzahlenSeries.tex')
