import duckdb, sys
con = duckdb.connect()
con.execute(f"CREATE VIEW raw AS SELECT * FROM read_parquet('{sys.argv[1]}')")
con.execute("""
CREATE TABLE sr AS SELECT SRNumber, RequestType, Status, RequestSource, CD, CreatedDate, ClosedDate,
  date_diff('second', CreatedDate, ClosedDate)/86400.0 AS days_to_close
FROM raw WHERE Owner='LASAN' AND RequestType IN ('Bulky Items','Illegal Dumping Pickup','Metal/Household Appliances','Electronic Waste')""")
con.execute("""
COPY (SELECT SRNumber AS RequestID, RequestType, Status, RequestSource AS Channel,
  CASE WHEN CD IS NULL THEN 'Unknown' ELSE 'CD ' || CAST(CAST(CD AS INT) AS VARCHAR) END AS CouncilDistrict,
  CAST(CD AS INT) AS DistrictNum,
  CAST(CreatedDate AS DATE) AS CreatedDate, CAST(ClosedDate AS DATE) AS ClosedDate,
  CASE WHEN Status='Closed' THEN round(days_to_close,2) END AS DaysToClose,
  CASE WHEN ClosedDate IS NULL THEN 1 ELSE 0 END AS IsUnresolved,
  isodow(CreatedDate) AS WeekdayNum, dayname(CreatedDate) AS Weekday,
  month(CreatedDate) AS MonthNum, monthname(CreatedDate) AS Month
 FROM sr ORDER BY CreatedDate) TO 'la311_requests_2024.csv' (HEADER)""")
con.execute("""
COPY (WITH weeks AS (SELECT ws AS week_end_minus, ws + INTERVAL 7 DAY AS we FROM range(TIMESTAMP '2024-01-01', TIMESTAMP '2024-12-30', INTERVAL 7 DAY) t(ws)),
types AS (SELECT DISTINCT RequestType FROM sr)
SELECT CAST(w.week_end_minus AS DATE) AS WeekStart, t.RequestType,
 (SELECT count(*) FROM sr WHERE sr.RequestType=t.RequestType AND CreatedDate>=w.week_end_minus AND CreatedDate<w.we) AS Intake,
 (SELECT count(*) FROM sr WHERE sr.RequestType=t.RequestType AND ClosedDate>=w.week_end_minus AND ClosedDate<w.we) AS Closed,
 (SELECT count(*) FROM sr WHERE sr.RequestType=t.RequestType AND CreatedDate<w.we AND (ClosedDate IS NULL OR ClosedDate>=w.we)) AS OpenBacklog
FROM weeks w CROSS JOIN types t ORDER BY 1,2) TO 'la311_weekly_backlog_2024.csv' (HEADER)""")
# checks
r = duckdb.read_csv('la311_requests_2024.csv')
print(duckdb.sql("SELECT RequestType, count(*) n, round(100*avg(IsUnresolved),1) pct_unres, round(median(DaysToClose),2) med FROM r GROUP BY 1 ORDER BY n DESC").fetchall())
w = duckdb.read_csv('la311_weekly_backlog_2024.csv')
print(duckdb.sql("SELECT WeekStart, OpenBacklog FROM w WHERE RequestType='Illegal Dumping Pickup' ORDER BY 1").fetchall()[::51])
print(duckdb.sql("SELECT CouncilDistrict, round(100*avg(IsUnresolved),1) FROM r WHERE RequestType='Illegal Dumping Pickup' GROUP BY 1 ORDER BY 2 DESC").fetchall()[:2])
print(duckdb.sql("SELECT Weekday, count(*) FROM r WHERE RequestType='Illegal Dumping Pickup' GROUP BY 1 ORDER BY 2 DESC LIMIT 1").fetchall())
print(duckdb.sql("SELECT Channel, round(100.0*count(*)/sum(count(*)) over(),1), round(median(DaysToClose),2) FROM r WHERE RequestType='Illegal Dumping Pickup' GROUP BY 1 ORDER BY 2 DESC LIMIT 3").fetchall())
print(duckdb.sql("SELECT count(*), count(*) FILTER (WHERE CouncilDistrict='Unknown') FROM r").fetchall())
