# python -m streamlit run """\\plcsrv-nfs01\shared\Operations\CNC\Dashboards\Setup Gauge.py""" --server.port 8503 --server.enableXsrfProtection false


import pyodbc
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

def get_connection():
    return pyodbc.connect(
        "DRIVER={ODBC Driver 17 for SQL Server};"
        "SERVER=ecpapp4;"
        "DATABASE=199;"
        "Trusted_Connection=yes;"
    )

query = """
SELECT DISTINCT
	LTRIM(RTRIM(a.mach_no)) AS mach_no,
	CASE 
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN NULL
		WHEN a.ord_no IS NULL and y.in_progress = 'Y' THEN y.setup
		ELSE a.setup END AS setup,
	CASE 
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN NULL
		ELSE y.qty_complete END AS qty_complete,
	CASE 
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN NULL
		ELSE round(h.total_hours, 1) END AS hours,
	CASE 
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN 'N'
		ELSE 'Y' END AS in_progress,
	CASE
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN 'White'
		WHEN a.ord_no IS NULL AND y.in_progress = 'Y' AND y.setup = 'N' THEN 'Lt Green'
		WHEN a.ord_no IS NULL AND y.in_progress = 'Y' AND y.setup = 'Y' THEN 'Lt Yellow'
		WHEN a.setup = 'Y' THEN 'Dk Yellow'
		WHEN a.setup = 'N' THEN 'Dk Green'
		ELSE 'White' END AS bar_color_code, 
	CASE
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN 'Empty Machine'
		WHEN a.ord_no IS NULL AND y.in_progress = 'Y' AND y.setup = 'N' THEN 'Run in progress, not clocked in'
		WHEN a.ord_no IS NULL AND y.in_progress = 'Y' AND y.setup = 'Y' THEN 'Setup in progress, not clocked in'
		WHEN a.setup = 'Y' THEN 'Setup in progress'
		WHEN a.setup = 'N' THEN 'Run in progress'
		ELSE 'Empty Machine' END AS bar_color_desc,
	CASE
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN 'Black'
		WHEN a.ord_no IS NULL AND y.in_progress = 'Y' AND y.setup = 'N' AND h.total_hours > IIF(d.std_lbr_hr = 0, 4, 1.3 * d.std_lbr_hr * d.qty) THEN 'Red'
		WHEN a.ord_no IS NULL AND y.in_progress = 'Y' AND y.setup = 'Y' AND h.total_hours > IIF(d.setup_std_lbr_hrs = 0, 2, 1.3 * d.setup_std_lbr_hrs) THEN 'Red'
		WHEN a.setup = 'Y' AND h.total_hours > IIF(d.setup_std_lbr_hrs = 0, 2, 1.3 * d.setup_std_lbr_hrs) THEN 'Red'
		WHEN a.setup = 'N' AND h.total_hours > IIF(d.std_lbr_hr = 0, 4, 1.3 * d.std_lbr_hr * d.qty) THEN 'Red'
		ELSE 'Black' END AS number_color_code, 
	IIF(a.ord_no IS NULL AND y.in_progress = 'N', NULL, hr.fullname) AS fullname,
	IIF(d.std_lbr_hr = 0, 4, 1.3 * d.std_lbr_hr * d.qty) AS max_run_time,
	IIF(d.setup_std_lbr_hrs = 0, 2, 1.3 * d.setup_std_lbr_hrs) AS max_setup_time,
	CASE
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN NULL
		WHEN a.ord_no IS NULL AND y.setup = 'Y' THEN IIF(d.setup_std_lbr_hrs = 0, 2, d.setup_std_lbr_hrs)
		WHEN a.ord_no IS NOT NULL AND a.setup = 'Y' THEN IIF(d.setup_std_lbr_hrs = 0, 2, d.setup_std_lbr_hrs)
		WHEN a.ord_no IS NULL AND y.setup = 'N' THEN IIF(d.std_lbr_hr = 0, 4, d.std_lbr_hr * d.qty)
		WHEN a.ord_no IS NOT NULL AND a.setup = 'N' THEN IIF(d.std_lbr_hr = 0, 4, d.std_lbr_hr * d.qty)
		ELSE NULL END AS expected_time

FROM 
	--Query A
	(SELECT	m.mach_no,
				l.ord_no,
				l.oper_no,
				l.UDF2 AS setup,
				l.emp_no AS emp_no,
				'Y' AS in_progress,
				start_tm AS oper_start_dt,
				l.item_no AS item_no
		FROM (SELECT DISTINCT mach_no
				FROM wsSFCLabor 
				WHERE dept = 'CNC'
				AND mach_no NOT IN ('ID', '', 'PR6')
				AND start_tm > '2025-01-01'
				) m  
		LEFT JOIN wsSFCLabor l ON l.mach_no = m.mach_no 
								AND l.dept = 'cnc' 
								AND l.end_tm IS NULL 
								AND l.start_tm > '2025-01-01'
		) a
LEFT JOIN 	
	--Query Y
	(SELECT l.mach_no,
		l.ord_no,
		l.oper_no, 
		l.UDF2 AS setup,
		l.emp_no,
		SUM(l.qty_complete) OVER (PARTITION BY l.ord_no, l.oper_no) AS qty_complete,
		d.qty,
		CASE 
			WHEN l.UDF2 = 'Y' THEN 'Y'
			WHEN SUM(l.qty_complete) OVER (PARTITION BY l.ord_no, l.oper_no) < d.qty THEN 'Y'
		ELSE 'N' END AS in_progress,
		l.start_tm,
		RANK() OVER (PARTITION BY l.mach_no ORDER BY l.end_tm DESC) AS rank,
		l.item_no
	FROM wsSFCLabor l
	JOIN sfdtlfil_sql d ON d.ord_no = l.ord_no AND d.oper_no = l.oper_no AND d.oper_seq_no = 0
	WHERE l.end_tm IS NOT NULL
		AND l.dept = 'CNC'
		AND l.mach_no NOT IN ('ID', '')
		AND l.start_tm > '2025-01-01') y ON y.mach_no = a.mach_no	AND y.rank = 1
LEFT JOIN 
	--Query H
	(SELECT t.ord_no, 
		t.oper_no,
		MIN(t.start_dt) AS start_dt,
		SUM(t.hours) AS total_hours
	FROM
		(SELECT e.ord_no,
			e.oper_no,
			MIN(e.start_tm) AS start_dt,
			SUM(Iif(e.UDF8 IS NULL, e.lbr_hrs, e.UDF8)) AS hours
		FROM wsSFCLabor e
		WHERE e.end_tm IS NOT NULL
			AND e.dept = 'CNC'
			AND e.mach_no NOT IN ('ID', '')
			AND e.start_tm > '2025-01-01'
		GROUP BY e.ord_no,
			e.oper_no
		UNION
		SELECT p.ord_no,
			p.oper_no,
			p.start_tm AS start_dt,
			Cast(Datediff(MINUTE, p.start_tm, Getdate()) AS DECIMAL) / 60 AS hours
		FROM wsSFCLabor p
		WHERE p.end_tm IS NULL
			AND p.dept = 'CNC'
			AND p.mach_no NOT IN ('ID', '', 'PR6')
			AND p.start_tm > '2025-01-01') t
	GROUP BY t.ord_no, 
		t.oper_no
	) h ON h.ord_no = ISNULL(a.ord_no, y.ord_no) AND h.oper_no = ISNULL(a.oper_no, y.oper_no)
LEFT JOIN humres hr ON hr.res_id = ISNULL(a.emp_no, y.emp_no)
JOIN sfdtlfil_sql d ON d.ord_no = ISNULL(a.ord_no, y.ord_no) AND d.oper_no = ISNULL(a.oper_no, y.oper_no) AND d.oper_seq_no = 0
order by 1
"""

detail_query = """
SELECT 
	LTRIM(RTRIM(a.mach_no)) AS mach_no,
	CASE 
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN NULL
		WHEN a.ord_no IS NULL and y.in_progress = 'Y' THEN y.ord_no
		ELSE a.ord_no END AS ord_no,
	CASE 
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN NULL
		WHEN a.ord_no IS NULL and y.in_progress = 'Y' THEN y.oper_no
		ELSE a.oper_no END AS oper_no,
	IIF(a.ord_no IS NULL AND y.in_progress = 'N', NULL, dbo.ProperCase(hr.fullname)) AS employee,
	CASE 
		WHEN a.ord_no IS NULL AND y.in_progress = 'N' THEN NULL
		WHEN a.ord_no IS NULL and y.in_progress = 'Y' THEN y.item_no
		ELSE a.item_no END AS item_no

FROM 
	--Query A
	(SELECT	m.mach_no,
				l.ord_no,
				l.oper_no,
				l.UDF2 AS setup,
				l.emp_no AS emp_no,
				'Y' AS in_progress,
				start_tm AS oper_start_dt,
				l.item_no AS item_no
		FROM (SELECT DISTINCT mach_no
				FROM wsSFCLabor 
				WHERE dept = 'CNC'
				AND mach_no NOT IN ('ID', '', 'PR6')
				AND start_tm > '2025-01-01'
				) m  
		LEFT JOIN wsSFCLabor l ON l.mach_no = m.mach_no 
								AND l.dept = 'cnc' 
								AND l.end_tm IS NULL 
								AND l.start_tm > '2025-01-01'
		) a
LEFT JOIN 	
	--Query Y
	(SELECT l.mach_no,
		l.ord_no,
		l.oper_no, 
		l.UDF2 AS setup,
		l.emp_no,
		SUM(l.qty_complete) OVER (PARTITION BY l.ord_no, l.oper_no) AS qty_complete,
		d.qty,
		CASE 
			WHEN l.UDF2 = 'Y' THEN 'Y'
			WHEN SUM(l.qty_complete) OVER (PARTITION BY l.ord_no, l.oper_no) < d.qty THEN 'Y'
		ELSE 'N' END AS in_progress,
		l.start_tm,
		RANK() OVER (PARTITION BY l.mach_no ORDER BY l.end_tm DESC) AS rank,
		l.item_no
	FROM wsSFCLabor l
	JOIN sfdtlfil_sql d ON d.ord_no = l.ord_no AND d.oper_no = l.oper_no AND d.oper_seq_no = 0
	WHERE l.end_tm IS NOT NULL
		AND l.dept = 'CNC'
		AND l.mach_no NOT IN ('ID', '')
		AND l.start_tm > '2025-01-01') y ON y.mach_no = a.mach_no	AND y.rank = 1
LEFT JOIN humres hr ON hr.res_id = ISNULL(a.emp_no, y.emp_no)
order by 1
"""






conn = get_connection()
cnc_data = pd.read_sql(query, conn)
detail_data = pd.read_sql(detail_query,conn)

colors = {'Lt Yellow':'#e0cfa7', 'Dk Yellow':'#d7a449', 'Lt Green':'#c9d38c', 'Dk Green':'#659734', 'Black':'#000000', 'Red':'#de1c1c', 'White': '#FFFFFF'}
bcolors = [colors[key] for key in ['Lt Yellow', 'Dk Yellow', 'Lt Green', 'Dk Green']]


#BR1 Data:
br1 = cnc_data[cnc_data["mach_no"] == "BR1"].reset_index(drop=True).iloc[0]
br1_setup = br1['setup']
br1_hours = br1['hours']
br1_bar_color = br1['bar_color_code']
br1_num_color = br1['number_color_code']

if br1_setup == 'N':
    br1_max = br1['max_run_time']
else:
    br1_max = br1['max_setup_time']
    
br1_exp_time = br1['expected_time']


br1_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = br1_hours,
    number={'font': {'color': colors[br1_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "BR1",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, br1_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[br1_bar_color]}, 
             'steps' : [
                 {'range': [0, br1_exp_time], 'color': '#f2f2f2'},
                 {'range': [br1_exp_time, br1_max], 'color': '#e6e6e6'}],
             }))



# BR2 Data:
br2 = cnc_data[cnc_data["mach_no"] == "BR2"].reset_index(drop=True).iloc[0]
br2_setup = br2['setup']
br2_hours = br2['hours']
br2_bar_color = br2['bar_color_code']
br2_num_color = br2['number_color_code']

if br2_setup == 'N':
    br2_max = br2['max_run_time']
else:
    br2_max = br2['max_setup_time']
    
br2_exp_time = br2['expected_time']


br2_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = br2_hours,
    number={'font': {'color': colors[br2_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "BR2",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, br2_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[br2_bar_color]}, 
             'steps' : [
                 {'range': [0, br2_exp_time], 'color': '#f2f2f2'},
                 {'range': [br2_exp_time, br2_max], 'color': '#e6e6e6'}],
             }))


#BR3 Data:
br3 = cnc_data[cnc_data["mach_no"] == "BR3"].reset_index(drop=True).iloc[0]
br3_setup = br3['setup']
br3_hours = br3['hours']
br3_bar_color = br3['bar_color_code']
br3_num_color = br3['number_color_code']

if br3_setup == 'N':
    br3_max = br3['max_run_time']
else:
    br3_max = br3['max_setup_time']
    
br3_exp_time = br3['expected_time']


br3_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = br3_hours,
    number={'font': {'color': colors[br3_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "BR3",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, br3_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[br3_bar_color]}, 
             'steps' : [
                 {'range': [0, br3_exp_time], 'color': '#f2f2f2'},
                 {'range': [br3_exp_time, br3_max], 'color': '#e6e6e6'}],
             }))

#BR4 data:
br4 = cnc_data[cnc_data["mach_no"] == "BR4"].reset_index(drop=True).iloc[0]
br4_setup = br4['setup']
br4_hours = br4['hours']
br4_bar_color = br4['bar_color_code']
br4_num_color = br4['number_color_code']

if br4_setup == 'N':
    br4_max = br4['max_run_time']
else:
    br4_max = br4['max_setup_time']
    
br4_exp_time = br4['expected_time']


br4_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = br4_hours,
    number={'font': {'color': colors[br4_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "BR4",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, br4_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[br4_bar_color]}, 
             'steps' : [
                 {'range': [0, br4_exp_time], 'color': '#f2f2f2'},
                 {'range': [br4_exp_time, br4_max], 'color': '#e6e6e6'}],
             }))

#BR5 Data:
br5 = cnc_data[cnc_data["mach_no"] == "BR5"].reset_index(drop=True).iloc[0]
br5_setup = br5['setup']
br5_hours = br5['hours']
br5_bar_color = br5['bar_color_code']
br5_num_color = br5['number_color_code']

if br5_setup == 'N':
    br5_max = br5['max_run_time']
else:
    br5_max = br5['max_setup_time']
    
br5_exp_time = br5['expected_time']


br5_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = br5_hours,
    number={'font': {'color': colors[br5_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "BR5",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, br5_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[br5_bar_color]}, 
             'steps' : [
                 {'range': [0, br5_exp_time], 'color': '#f2f2f2'},
                 {'range': [br5_exp_time, br5_max], 'color': '#e6e6e6'}],
             }))

#br6 Data:
br6 = cnc_data[cnc_data["mach_no"] == "BR6"].reset_index(drop=True).iloc[0]
br6_setup = br6['setup']
br6_hours = br6['hours']
br6_bar_color = br6['bar_color_code']
br6_num_color = br6['number_color_code']

if br6_setup == 'N':
    br6_max = br6['max_run_time']
else:
    br6_max = br6['max_setup_time']
    
br6_exp_time = br6['expected_time']


br6_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = br6_hours,
    number={'font': {'color': colors[br6_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "BR6",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, br6_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[br6_bar_color]}, 
             'steps' : [
                 {'range': [0, br6_exp_time], 'color': '#f2f2f2'},
                 {'range': [br6_exp_time, br6_max], 'color': '#e6e6e6'}],
             }))

#H10/ CNC10 Data:
h10 = cnc_data[cnc_data["mach_no"] == "H10"].reset_index(drop=True).iloc[0]
h10_setup = h10['setup']
h10_hours = h10['hours']
h10_bar_color = h10['bar_color_code']
h10_num_color = h10['number_color_code']

if h10_setup == 'N':
    h10_max = h10['max_run_time']
else:
    h10_max = h10['max_setup_time']
    
h10_exp_time = h10['expected_time']


h10_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = h10_hours,
    number={'font': {'color': colors[h10_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "CNC10",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, h10_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[h10_bar_color]}, 
             'steps' : [
                 {'range': [0, h10_exp_time], 'color': '#f2f2f2'},
                 {'range': [h10_exp_time, h10_max], 'color': '#e6e6e6'}],
             }))

#hr2 Data:
hr2 = cnc_data[cnc_data["mach_no"] == "HR2"].reset_index(drop=True).iloc[0]
hr2_setup = hr2['setup']
hr2_hours = hr2['hours']
hr2_bar_color = hr2['bar_color_code']
hr2_num_color = hr2['number_color_code']

if hr2_setup == 'N':
    hr2_max = hr2['max_run_time']
else:
    hr2_max = hr2['max_setup_time']
    
hr2_exp_time = hr2['expected_time']


hr2_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = hr2_hours,
    number={'font': {'color': colors[hr2_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "HR2",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, hr2_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[hr2_bar_color]}, 
             'steps' : [
                 {'range': [0, hr2_exp_time], 'color': '#f2f2f2'},
                 {'range': [hr2_exp_time, hr2_max], 'color': '#e6e6e6'}],
             }))


#hr3 Data:
hr3 = cnc_data[cnc_data["mach_no"] == "HR3"].reset_index(drop=True).iloc[0]
hr3_setup = hr3['setup']
hr3_hours = hr3['hours']
hr3_bar_color = hr3['bar_color_code']
hr3_num_color = hr3['number_color_code']

if hr3_setup == 'N':
    hr3_max = hr3['max_run_time']
else:
    hr3_max = hr3['max_setup_time']
    
hr3_exp_time = hr3['expected_time']


hr3_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = hr3_hours,
    number={'font': {'color': colors[hr3_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "HR3",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, hr3_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[hr3_bar_color]}, 
             'steps' : [
                 {'range': [0, hr3_exp_time], 'color': '#f2f2f2'},
                 {'range': [hr3_exp_time, hr3_max], 'color': '#e6e6e6'}],
             }))


#hr4 Data:
hr4 = cnc_data[cnc_data["mach_no"] == "HR4"].reset_index(drop=True).iloc[0]
hr4_setup = hr4['setup']
hr4_hours = hr4['hours']
hr4_bar_color = hr4['bar_color_code']
hr4_num_color = hr4['number_color_code']

if hr4_setup == 'N':
    hr4_max = hr4['max_run_time']
else:
    hr4_max = hr4['max_setup_time']
    
hr4_exp_time = hr4['expected_time']


hr4_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = hr4_hours,
    number={'font': {'color': colors[hr4_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "HR4",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, hr4_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[hr4_bar_color]}, 
             'steps' : [
                 {'range': [0, hr4_exp_time], 'color': '#f2f2f2'},
                 {'range': [hr4_exp_time, hr4_max], 'color': '#e6e6e6'}],
             }))

#hr5 Data:
hr5 = cnc_data[cnc_data["mach_no"] == "HR5"].reset_index(drop=True).iloc[0]
hr5_setup = hr5['setup']
hr5_hours = hr5['hours']
hr5_bar_color = hr5['bar_color_code']
hr5_num_color = hr5['number_color_code']

if hr5_setup == 'N':
    hr5_max = hr5['max_run_time']
else:
    hr5_max = hr5['max_setup_time']
    
hr5_exp_time = hr5['expected_time']


hr5_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = hr5_hours,
    number={'font': {'color': colors[hr5_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "HR5",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, hr5_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[hr5_bar_color]}, 
             'steps' : [
                 {'range': [0, hr5_exp_time], 'color': '#f2f2f2'},
                 {'range': [hr5_exp_time, hr5_max], 'color': '#e6e6e6'}],
             }))


#hr7 Data:
hr7 = cnc_data[cnc_data["mach_no"] == "HR7"].reset_index(drop=True).iloc[0]
hr7_setup = hr7['setup']
hr7_hours = hr7['hours']
hr7_bar_color = hr7['bar_color_code']
hr7_num_color = hr7['number_color_code']

if hr7_setup == 'N':
    hr7_max = hr7['max_run_time']
else:
    hr7_max = hr7['max_setup_time']
    
hr7_exp_time = hr7['expected_time']


hr7_fig = go.Figure(go.Indicator(
    domain = {'x': [0, 1], 'y': [0, 1]},
    value = hr7_hours,
    number={'font': {'color': colors[hr7_num_color]}}, 
    mode = "gauge+number",
    title={
        'text': "HR7",
        'font': {
            'size': 40,         # Change this to your desired font size
            'color': "#194d76",   # Optional: change title color
#             'family': "Segoe UI"   # Optional: change font family
        }
    },
    gauge = {'axis': {'range': [0, hr7_max], 'tickfont': {'size': 18}},
             'bar': {'color': colors[hr7_bar_color]}, 
             'steps' : [
                 {'range': [0, hr7_exp_time], 'color': '#f2f2f2'},
                 {'range': [hr7_exp_time, hr7_max], 'color': '#e6e6e6'}],
             }))

#Set Gauge size:
g_width = 325
g_height = 325
br1_fig.update_layout(width = g_width, height = g_height)
br2_fig.update_layout(width = g_width, height = g_height)
br3_fig.update_layout(width = g_width, height = g_height)
br4_fig.update_layout(width = g_width, height = g_height)
br5_fig.update_layout(width = g_width, height = g_height)
br6_fig.update_layout(width = g_width, height = g_height)
h10_fig.update_layout(width = g_width, height = g_height)
hr2_fig.update_layout(width = g_width, height = g_height)
hr3_fig.update_layout(width = g_width, height = g_height)
hr4_fig.update_layout(width = g_width, height = g_height)
hr5_fig.update_layout(width = g_width, height = g_height)
hr7_fig.update_layout(width = g_width, height = g_height)


#Detail Grids:
br1_details = detail_data[detail_data["mach_no"] == "BR1"]
br2_details = detail_data[detail_data["mach_no"] == "BR2"]
br3_details = detail_data[detail_data["mach_no"] == "BR3"]
br4_details = detail_data[detail_data["mach_no"] == "BR4"]
br5_details = detail_data[detail_data["mach_no"] == "BR5"]
br6_details = detail_data[detail_data["mach_no"] == "BR6"]
h10_details = detail_data[detail_data["mach_no"] == "H10"]
hr2_details = detail_data[detail_data["mach_no"] == "HR2"]
hr3_details = detail_data[detail_data["mach_no"] == "HR3"]
hr4_details = detail_data[detail_data["mach_no"] == "HR4"]
hr5_details = detail_data[detail_data["mach_no"] == "HR5"]
hr7_details = detail_data[detail_data["mach_no"] == "HR7"]

detail_column_config = {"ord_no": st.column_config.TextColumn("Ord No"),
                "item_no": st.column_config.TextColumn("Item No"),
                "employee": st.column_config.TextColumn("Employee")}


st.set_page_config(
    page_title=f"CNC Gauge",
    layout="wide",
    initial_sidebar_state="collapsed",
)
# st.title("CNC Gauge", width = 'stretch' )

col1, col2, col3, col4, col5 = st.columns(5)

with col1:
    st.plotly_chart(br1_fig, use_container_width=True)
    st.dataframe(br1_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config= detail_column_config)

    st.plotly_chart(br6_fig, use_container_width=True)
    st.dataframe(br6_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)

with col2:
    st.plotly_chart(br2_fig)
    st.dataframe(br2_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)

with col3:
    st.plotly_chart(br3_fig)
    st.dataframe(br3_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)
    
    st.write("")
    st.write("")
    st.write("")
    

    key = pd.DataFrame({"Color Description": ['Setup in progress, not clocked in', 'Setup in progress', 'Run in progress, not clocked in', 'Run in Progress']})
    styled_key = key.style.apply(
        lambda _: [f'background-color: {bcolor}' for bcolor in bcolors],
        axis=0
    )
    st.dataframe(styled_key, hide_index=True)
    

with col4:
    st.plotly_chart(br4_fig)
    st.dataframe(br4_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)

with col5:
    st.plotly_chart(br5_fig)
    st.dataframe(br5_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)

    st.plotly_chart(h10_fig)
    st.dataframe(h10_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)



ncol1, ncol2, ncol3, ncol4, ncol5 = st.columns(5)

with ncol1:
    st.plotly_chart(hr2_fig)
    st.dataframe(hr2_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)

with ncol2:
    st.plotly_chart(hr3_fig)
    st.dataframe(hr3_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)

with ncol3:
    st.plotly_chart(hr4_fig)
    st.dataframe(hr4_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)

with ncol4:
    st.plotly_chart(hr5_fig)
    st.dataframe(hr5_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
                column_config=detail_column_config)

with ncol5:
    st.plotly_chart(hr7_fig)
    st.dataframe(hr7_details, hide_index=True, column_order = ("ord_no", "item_no", "employee"),
            column_config=detail_column_config)

