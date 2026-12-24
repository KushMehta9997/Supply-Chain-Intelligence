"""Build a portable, four-page Power BI report from the reconciled SQL exports."""
from pathlib import Path
import base64,zlib,json,uuid,csv,io
ROOT=Path(__file__).resolve().parents[1]
R=ROOT/"powerbi/report"
NAME="Supply Chain Intelligence"
REPORT=R/(NAME+".Report")
MODEL=R/(NAME+".SemanticModel")
DEF=MODEL/"definition"
NAVY="#173B4A"; TEAL="#147D83"; GOLD="#D78F31"; WHITE="#FFFFFF"; PALE="#DAE9EC"; GRAY="#46636C"

def ident(name): return uuid.uuid5(uuid.NAMESPACE_URL,"supply-chain-intelligence/"+name).hex[:20]
def uid(name): return str(uuid.uuid5(uuid.NAMESPACE_URL,"supply-chain-intelligence/"+name))
def writejson(file,value):
    file.parent.mkdir(parents=True,exist_ok=True)
    file.write_text(json.dumps(value,indent=2),encoding="utf-8")

TABLES={
 "Monthly Sales":("monthly_sales",{"month":"dateTime","store_id":"string","state_id":"string","dept_id":"string","cat_id":"string","units":"int64","revenue":"double"},{
   "Historical Revenue":("SUM('Monthly Sales'[revenue])","$#,0"),
   "Units Sold":("SUM('Monthly Sales'[units])","#,0"),
   "Stores Covered":("DISTINCTCOUNT('Monthly Sales'[store_id])","#,0"),
   "Departments Covered":("DISTINCTCOUNT('Monthly Sales'[dept_id])","#,0")}),
 "Forecast Daily":("forecast_daily",{"date":"dateTime","day":"int64","store_id":"string","state_id":"string","dept_id":"string","cat_id":"string","phase":"string",
   "actual_units":"double","model_units":"double","baseline_units":"double","planned_units":"double","model_abs_error":"double","baseline_abs_error":"double","model_squared_error":"double","baseline_squared_error":"double","observed_rows":"int64"},{
   "Actual Demand":("SUM('Forecast Daily'[actual_units])","#,0"),
   "LightGBM Demand":("SUM('Forecast Daily'[model_units])","#,0"),
   "Seasonal Demand":("SUM('Forecast Daily'[baseline_units])","#,0"),
   "Planned Demand":("SUM('Forecast Daily'[planned_units])","#,0"),
   "Forecast Units":("CALCULATE([Planned Demand], 'Forecast Daily'[phase] = \"Forecast\")","#,0"),
   "LightGBM WAPE":("DIVIDE(SUM('Forecast Daily'[model_abs_error]),[Actual Demand])","0.00%"),
   "Baseline WAPE":("DIVIDE(SUM('Forecast Daily'[baseline_abs_error]),[Actual Demand])","0.00%"),
   "LightGBM RMSE":("SQRT(DIVIDE(SUM('Forecast Daily'[model_squared_error]),SUM('Forecast Daily'[observed_rows])))","0.00"),
   "Baseline RMSE":("SQRT(DIVIDE(SUM('Forecast Daily'[baseline_squared_error]),SUM('Forecast Daily'[observed_rows])))","0.00")}),
 "Inventory Plan":("inventory_plan",{"series_id":"int64","item_id":"string","store_id":"string","state_id":"string","dept_id":"string","cat_id":"string","lead_days":"int64",
    "assumed_on_hand":"double","safety_stock":"double","lead_demand":"double","reorder_point":"double","recommended_order":"double","at_risk":"int64","lead_label":"string"},{
    "Lead Time Days":("SELECTEDVALUE('Inventory Plan'[lead_days],7)","#,0"),
    "Scenario Orders":("CALCULATE(SUM('Inventory Plan'[recommended_order]), 'Inventory Plan'[lead_days] = SELECTEDVALUE('Inventory Plan'[lead_days],7))","#,0"),
    "Scenario Safety Stock":("CALCULATE(SUM('Inventory Plan'[safety_stock]), 'Inventory Plan'[lead_days] = SELECTEDVALUE('Inventory Plan'[lead_days],7))","#,0"),
    "Scenario At Risk":("CALCULATE(SUM('Inventory Plan'[at_risk]), 'Inventory Plan'[lead_days] = SELECTEDVALUE('Inventory Plan'[lead_days],7))","#,0"),
    "Scenario Series":("CALCULATE(COUNTROWS('Inventory Plan'), 'Inventory Plan'[lead_days] = SELECTEDVALUE('Inventory Plan'[lead_days],7))","#,0"),
    "Risk Rate":("DIVIDE([Scenario At Risk],[Scenario Series])","0.0%")}),
 "Product Sales":("product_sales",{"series_id":"int64","item_id":"string","store_id":"string","state_id":"string","dept_id":"string","cat_id":"string","units":"int64","revenue":"double","trailing_28_units":"int64","trailing_year_revenue":"double"},{
    "Products Covered":("DISTINCTCOUNT('Product Sales'[item_id])","#,0"),
    "SKU Store Pairs":("DISTINCTCOUNT('Product Sales'[series_id])","#,0"),
    "Annual Revenue":("SUM('Product Sales'[trailing_year_revenue])","$#,0"),
    "Recent Units":("SUM('Product Sales'[trailing_28_units])","#,0"),
    "Product Revenue":("SUM('Product Sales'[revenue])","$#,0")})
}

def create_model():
    DEF.joinpath("tables").mkdir(parents=True,exist_ok=True)
    writejson(MODEL/"definition.pbism",{"$schema":"https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json","version":"4.2","settings":{}})
    writejson(MODEL/".platform",{"$schema":"https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json","metadata":{"type":"SemanticModel","displayName":NAME},"config":{"version":"2.0","logicalId":uid("model")}})
    (DEF/"database.tmdl").write_text("database\n\tcompatibilityLevel: 1600\n",encoding="utf-8")
    model="model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n"
    model+="\n"+"\n".join("ref table '"+name+"'" for name in TABLES)+"\n"
    (DEF/"model.tmdl").write_text(model,encoding="utf-8")
    all_dax=[]
    for table,(file,types,measures) in TABLES.items():
        csvfile=ROOT/"outputs"/(file+".csv")
        with csvfile.open(encoding="utf-8-sig",newline="") as f:
            rows=list(csv.reader(f))
        if table=="Monthly Sales":
            for row in rows[1:]: row[0]+="-01"
        if table=="Inventory Plan":
            lead_col=rows[0].index("lead_days")
            rows[0].append("lead_label")
            for row in rows[1:]: row.append(f"{int(row[lead_col]):02d} days")
        assert rows[0]==list(types),file
        buf=io.StringIO()
        csv.writer(buf,lineterminator="\n").writerows(rows)
        data=buf.getvalue().encode("utf-8")
        co=zlib.compressobj(level=9,wbits=-15)
        enc=base64.b64encode(co.compress(data)+co.flush()).decode()
        # Break long literal into concatenated chunks, keeping model text reproducible.
        encoded=" & ".join('"'+enc[i:i+50000]+'"' for i in range(0,len(enc),50000))
        t=f"table '{table}'\n\tlineageTag: {uid(table)}\n"
        for col,typ in types.items():
            t+=f"\n\tcolumn {col}\n\t\tdataType: {typ}\n\t\tlineageTag: {uid(table+col)}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {col}\n"
            if typ=="dateTime": t+="\t\tformatString: "+("MMM yyyy" if col=="month" else "dd MMM")+"\n"
        for measure,(expression,fmt) in measures.items():
            t+=f"\n\tmeasure '{measure}' = {expression}\n\t\tformatString: {fmt}\n\t\tlineageTag: {uid(table+measure)}\n"
            all_dax.append(f"// {table}\n{measure} = {expression}\n")
        mtypes={"string":"type text","int64":"Int64.Type","double":"type number","dateTime":"type date"}
        ts=",".join('{"'+c+'",'+mtypes[k]+'}' for c,k in types.items())
        t+=f"""
\tpartition '{table}' = m
\t\tmode: import
\t\tsource =
\t\t\t\tlet
\t\t\t\t    Source = Csv.Document(Binary.Decompress(Binary.FromText({encoded},BinaryEncoding.Base64),Compression.Deflate),[Delimiter=",",Columns={len(types)},Encoding=65001,QuoteStyle=QuoteStyle.Csv]),
\t\t\t\t    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
\t\t\t\t    Typed = Table.TransformColumnTypes(Headers,{{{ts}}},"en-US")
\t\t\t\tin
\t\t\t\t    Typed

\tannotation PBI_ResultType = Table
"""
        (DEF/"tables"/(table+".tmdl")).write_text(t,encoding="utf-8")
    (ROOT/"powerbi/measures.dax").write_text("\n".join(all_dax),encoding="utf-8")

def lit(value):
    if isinstance(value,bool): value=str(value).lower()
    elif isinstance(value,(int,float)): value=f"{value}D"
    else: value="'"+value.replace("'","''")+"'"
    return {"expr":{"Literal":{"Value":value}}}
def fill(color): return {"solid":{"color":lit(color)}}
def props(**kw): return [{"properties":kw}]
def projection(table,name,kind):
    return {"field":{kind:{"Expression":{"SourceRef":{"Entity":table}},"Property":name}},"queryRef":f"{table}.{name}","nativeQueryRef":name}

def create_report():
    pages=REPORT/"definition/pages"
    index=json.loads((pages/"pages.json").read_text(encoding="utf-8-sig"))
    first=index["pageOrder"][0]
    original=json.loads((pages/first/"page.json").read_text(encoding="utf-8-sig"))
    names=["Executive Overview","Demand Forecast","Inventory Planning","Product & Store"]
    pageids=[first]+[ident("page"+x) for x in names[1:]]
    index.update(pageOrder=pageids,activePageName=first);writejson(pages/"pages.json",index)
    model=json.loads((ROOT/"outputs/model_metrics.json").read_text())
    subtitle="M5 Walmart study | 70 selected products × 10 stores | historical 2011–2016"
    for pageid,name in zip(pageids,names):
        page=pages/pageid
        meta=dict(original,name=pageid,displayName=name,width=1280,height=720,displayOption="FitToPage")
        writejson(page/"page.json",meta)
        n=0
        def add(label,kind,xywh,table,roles=None,objects=None,container=None):
            nonlocal n
            n+=1
            x,y,w,h=xywh; vid=ident(name+"/"+label)
            visual={"visualType":kind}
            if roles: visual["query"]={"queryState":{r:{"projections":[projection(table,f,k) for f,k in fields]} for r,fields in roles.items()}}
            if objects: visual["objects"]=objects
            if container: visual["visualContainerObjects"]=container
            visual["drillFilterOtherVisuals"]=True
            writejson(page/"visuals"/vid/"visual.json",{"$schema":"https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json","name":vid,"position":{"x":x,"y":y,"z":n*1000,"width":w,"height":h,"tabOrder":n*1000},"visual":visual})
        def container(title=None,bg=WHITE):
            c={"background":props(show=lit(True),color=fill(bg),transparency=lit(0))}
            if title:
                c["title"]=props(show=lit(True),text=lit(title),fontColor=fill(NAVY),fontSize=lit(12),bold=lit(True))
                c["subTitle"]=props(show=lit(False))
            return c
        def txt(label,coords,lines,bg=NAVY):
            paragraphs=[{"textRuns":[{"value":s,"textStyle":{"fontFamily":"Segoe UI","fontSize":f"{size}pt","fontWeight":"bold" if bold else "normal","color":color}}],"horizontalTextAlignment":"left"} for s,size,bold,color in lines]
            add(label,"textbox",coords,"",objects={"general":props(paragraphs=paragraphs)},container=container(bg=bg))
        def header(title,sub):
            txt("header",(16,12,1248,67),[(title,23,True,WHITE),(sub,10,False,PALE)])
        def cards(table,measures):
            for i,m in enumerate(measures):
                add("card"+str(i),"cardVisual",(16+i*312,88,300,110),table,{"Data":[(m,"Measure")]},
                    {"value":[{"properties":{"fontSize":lit(22),"labelDisplayUnits":lit(1)},"selector":{"id":"default"}}],"label":[{"properties":{"fontSize":lit(11)},"selector":{"id":"default"}}]},container())
        def chart(table,label,typ,coords,col,measures,color=TEAL,tip=None):
            fields={"Category":[(col,"Column")],"Y":[(m,"Measure") for m in measures]}
            if tip: fields["Tooltips"]=[(m,"Measure") for m in tip]
            objects={"dataPoint":props(defaultColor=fill(color))} if len(measures)==1 else None
            add(label,typ,coords,table,fields,objects,container(label))
        def slicer(table,label,col,coords):
            add(label,"slicer",coords,table,{"Values":[(col,"Column")]},{"data":props(mode=lit("Dropdown"))},container(label))
        if name==names[0]:
            t="Monthly Sales";header("SUPPLY CHAIN | EXECUTIVE OVERVIEW",subtitle)
            cards(t,["Historical Revenue","Units Sold","Stores Covered","Departments Covered"])
            chart(t,"Monthly historical revenue (USD)","lineChart",(16,210,804,240),"month",["Historical Revenue"],TEAL)
            chart(t,"Historical revenue by department","columnChart",(832,210,432,240),"dept_id",["Historical Revenue"],GOLD)
            chart(t,"Units sold by store","columnChart",(16,462,530,242),"store_id",["Units Sold"],TEAL)
            slicer(t,"Filter store","store_id",(558,462,269,112))
            slicer(t,"Filter category","cat_id",(839,462,425,112))
            txt("scope",(558,586,706,118),[("Scope & interpretation",13,True,NAVY),("70 products selected using 365 days before holdout; all stores. Partial final month (through 22 May 2016). Sales value = units × weekly price.",11,False,GRAY)],WHITE)
        elif name==names[1]:
            t="Forecast Daily"; header("DEMAND FORECAST | VALIDATION & NEXT 28 DAYS","Holdout: 25 Apr–22 May 2016 | Forecast: 23 May–19 Jun 2016 | "+model["planning_method"]+" selected")
            cards(t,["LightGBM WAPE","Baseline WAPE","LightGBM RMSE","Forecast Units"])
            chart(t,"Actual vs planned demand | daily units","lineChart",(16,210,1248,240),"date",["Actual Demand","Planned Demand"],TEAL,["Seasonal Demand"])
            chart(t,"Model vs baseline error by department","clusteredColumnChart",(16,462,804,242),"dept_id",["LightGBM WAPE","Baseline WAPE"],GOLD)
            slicer(t,"Filter store","store_id",(832,462,432,112));slicer(t,"Filter category","cat_id",(832,586,432,118))
        elif name==names[2]:
            t="Inventory Plan"; header("INVENTORY PLANNING | WHAT-IF SCENARIOS","Simulated on-hand = 7 days of trailing mean demand | safety stock uses z=1.645 and historical variability")
            cards(t,["Lead Time Days","Scenario At Risk","Scenario Orders","Scenario Safety Stock"])
            chart(t,"Stock risk by lead-time scenario","columnChart",(16,210,620,236),"lead_label",["Scenario At Risk"],GOLD)
            chart(t,"Suggested order units by lead time","columnChart",(648,210,616,236),"lead_label",["Scenario Orders"],TEAL)
            chart(t,"Reorder units by department (default 7 days)","columnChart",(16,458,620,246),"dept_id",["Scenario Orders"],GOLD)
            slicer(t,"Choose lead time (cards default to 7 days)","lead_days",(648,458,308,110))
            slicer(t,"Filter store","store_id",(968,458,296,110))
            txt("caveat",(648,580,616,124),[("Inventory assumptions",13,True,NAVY),("M5 has no actual inventory, lead-time or service-level records. Results are scenario estimates, not observed stockouts or savings.",11,False,GRAY)],WHITE)
        else:
            t="Product Sales"; header("PRODUCT & STORE | PERFORMANCE DRIVERS","Selected products and store coverage | trailing year ends 22 May 2016")
            cards(t,["Products Covered","SKU Store Pairs","Annual Revenue","Recent Units"])
            chart(t,"Trailing-year revenue by store","columnChart",(16,210,620,240),"store_id",["Annual Revenue"],TEAL)
            chart(t,"Trailing-year revenue by department","columnChart",(648,210,616,240),"dept_id",["Annual Revenue"],GOLD)
            chart(t,"Trailing-year product revenue (scroll for more)","barChart",(16,462,750,242),"item_id",["Annual Revenue"],TEAL)
            slicer(t,"Filter department","dept_id",(778,462,486,110));slicer(t,"Filter store","store_id",(778,584,486,120))
    print("Four dashboard pages and model generated.")

if __name__=="__main__":
    create_model(); create_report()

