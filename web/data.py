"""静态演示数据。

目前为静态展示界面，数据写死在这里（不涉及数据库）。
后续可替换为爬虫采集 / 数据库真实数据。
"""

CITIES = {
    "shenzhen": {
        "name": "深圳",
        "regions": ["南山区", "福田区", "宝安区"],
    },
    "beijing": {
        "name": "北京",
        "regions": ["朝阳区", "海淀区"],
    },
    "shanghai": {
        "name": "上海",
        "regions": ["浦东新区", "徐汇区"],
    },
}

# 每个区域：均价、环比、同比、在售套数、历史均价趋势、热门小区
REGION_DATA = {
    "南山区": {
        "city": "shenzhen",
        "avg_price": 98200,
        "mom": 1.2,
        "yoy": 5.8,
        "on_sale": 1826,
        "deals_30d": 274,
        "trend": [91200, 91800, 93100, 94000, 95500, 96100, 94800, 96900, 97500, 97000, 97800, 98200],
        "trend_labels": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
        "communities": [
            {"name": "华润城润府", "price": 128000, "change": 1.8, "year": 2018, "layout": "3室2厅", "area": "89㎡"},
            {"name": "深云村", "price": 86000, "change": 0.6, "year": 2006, "layout": "2室1厅", "area": "68㎡"},
            {"name": "桃源居", "price": 74500, "change": -0.4, "year": 2003, "layout": "3室2厅", "area": "96㎡"},
            {"name": "中海阳光棕榈园", "price": 103500, "change": 2.1, "year": 2011, "layout": "4室2厅", "area": "128㎡"},
        ],
        "segments": [
            {"label": "90㎡以下", "value": 31},
            {"label": "90-120㎡", "value": 38},
            {"label": "120-144㎡", "value": 19},
            {"label": "144㎡以上", "value": 12},
        ],
    },
    "福田区": {
        "city": "shenzhen",
        "avg_price": 91500,
        "mom": 0.7,
        "yoy": 3.4,
        "on_sale": 2143,
        "deals_30d": 318,
        "trend": [87300, 87900, 88400, 89000, 89600, 90200, 89900, 90800, 91100, 90900, 91000, 91500],
        "trend_labels": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
        "communities": [
            {"name": "香蜜湖一号", "price": 156000, "change": 2.6, "year": 2010, "layout": "4室2厅", "area": "160㎡"},
            {"name": "园岭新村", "price": 82000, "change": 0.2, "year": 1995, "layout": "2室1厅", "area": "62㎡"},
            {"name": "益田村", "price": 76000, "change": -0.8, "year": 1998, "layout": "3室1厅", "area": "85㎡"},
            {"name": "中投国际商务中心", "price": 112000, "change": 1.4, "year": 2015, "layout": "3室2厅", "area": "110㎡"},
        ],
        "segments": [
            {"label": "90㎡以下", "value": 36},
            {"label": "90-120㎡", "value": 35},
            {"label": "120-144㎡", "value": 18},
            {"label": "144㎡以上", "value": 11},
        ],
    },
    "宝安区": {
        "city": "shenzhen",
        "avg_price": 63400,
        "mom": 1.5,
        "yoy": 6.9,
        "on_sale": 3562,
        "deals_30d": 502,
        "trend": [56800, 57400, 58300, 59100, 60200, 60900, 60400, 61600, 62100, 62500, 62800, 63400],
        "trend_labels": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
        "communities": [
            {"name": "碧海云天", "price": 72000, "change": 1.1, "year": 2009, "layout": "3室2厅", "area": "105㎡"},
            {"name": "宝安中心区壹方城", "price": 89000, "change": 2.9, "year": 2017, "layout": "2室2厅", "area": "76㎡"},
            {"name": "流塘名苑", "price": 51500, "change": -0.3, "year": 2001, "layout": "3室1厅", "area": "92㎡"},
            {"name": "翻身幸福城", "price": 59800, "change": 0.9, "year": 2012, "layout": "4室2厅", "area": "135㎡"},
        ],
        "segments": [
            {"label": "90㎡以下", "value": 42},
            {"label": "90-120㎡", "value": 34},
            {"label": "120-144㎡", "value": 16},
            {"label": "144㎡以上", "value": 8},
        ],
    },
    "朝阳区": {
        "city": "beijing",
        "avg_price": 88200,
        "mom": -0.3,
        "yoy": 1.9,
        "on_sale": 4130,
        "deals_30d": 612,
        "trend": [85600, 86200, 87100, 87800, 88400, 89100, 88800, 89000, 88900, 88600, 88500, 88200],
        "trend_labels": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
        "communities": [
            {"name": "骏豪中央公园广场", "price": 142000, "change": 0.4, "year": 2016, "layout": "3室2厅", "area": "155㎡"},
            {"name": "望京西园", "price": 78600, "change": -0.9, "year": 2000, "layout": "2室1厅", "area": "70㎡"},
            {"name": "华贸公寓", "price": 96000, "change": 0.2, "year": 2005, "layout": "3室1厅", "area": "118㎡"},
            {"name": "常营民族家园", "price": 58000, "change": -1.2, "year": 2007, "layout": "3室2厅", "area": "100㎡"},
        ],
        "segments": [
            {"label": "90㎡以下", "value": 39},
            {"label": "90-120㎡", "value": 31},
            {"label": "120-144㎡", "value": 20},
            {"label": "144㎡以上", "value": 10},
        ],
    },
    "海淀区": {
        "city": "beijing",
        "avg_price": 106800,
        "mom": 0.5,
        "yoy": 4.1,
        "on_sale": 2874,
        "deals_30d": 401,
        "trend": [101000, 101800, 102600, 103400, 104300, 105100, 104600, 105800, 106200, 106100, 106400, 106800],
        "trend_labels": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
        "communities": [
            {"name": "万柳书院", "price": 186000, "change": 1.6, "year": 2015, "layout": "4室2厅", "area": "180㎡"},
            {"name": "中关村南大街小区", "price": 112000, "change": 0.3, "year": 1998, "layout": "2室1厅", "area": "66㎡"},
            {"name": "世纪城远大园", "price": 94000, "change": -0.5, "year": 2004, "layout": "3室2厅", "area": "108㎡"},
            {"name": "上地佳园", "price": 83600, "change": 1.0, "year": 2001, "layout": "3室1厅", "area": "96㎡"},
        ],
        "segments": [
            {"label": "90㎡以下", "value": 34},
            {"label": "90-120㎡", "value": 33},
            {"label": "120-144㎡", "value": 21},
            {"label": "144㎡以上", "value": 12},
        ],
    },
    "浦东新区": {
        "city": "shanghai",
        "avg_price": 72300,
        "mom": 0.9,
        "yoy": 3.2,
        "on_sale": 5241,
        "deals_30d": 733,
        "trend": [67200, 67800, 68500, 69100, 69800, 70400, 70100, 71100, 71600, 71800, 71700, 72300],
        "trend_labels": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
        "communities": [
            {"name": "汤臣一品", "price": 178000, "change": 0.8, "year": 2009, "layout": "4室2厅", "area": "245㎡"},
            {"name": "陆家嘴中央公寓", "price": 105000, "change": 1.2, "year": 2007, "layout": "3室2厅", "area": "142㎡"},
            {"name": "碧云国际社区", "price": 88600, "change": -0.4, "year": 2002, "layout": "3室2厅", "area": "126㎡"},
            {"name": "金桥湾清水苑", "price": 59400, "change": 0.6, "year": 2004, "layout": "2室2厅", "area": "88㎡"},
        ],
        "segments": [
            {"label": "90㎡以下", "value": 37},
            {"label": "90-120㎡", "value": 33},
            {"label": "120-144㎡", "value": 19},
            {"label": "144㎡以上", "value": 11},
        ],
    },
    "徐汇区": {
        "city": "shanghai",
        "avg_price": 96800,
        "mom": 1.1,
        "yoy": 4.7,
        "on_sale": 1690,
        "deals_30d": 248,
        "trend": [91200, 91900, 92700, 93500, 94300, 95100, 94800, 95800, 96200, 96400, 96700, 96800],
        "trend_labels": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
        "communities": [
            {"name": "衡山路公馆", "price": 165000, "change": 1.5, "year": 2013, "layout": "3室2厅", "area": "160㎡"},
            {"name": "徐家汇花园", "price": 102000, "change": 0.7, "year": 2006, "layout": "2室2厅", "area": "95㎡"},
            {"name": "田林新村", "price": 72600, "change": -0.6, "year": 1992, "layout": "2室1厅", "area": "64㎡"},
            {"name": "漕河泾开发区公寓", "price": 84500, "change": 1.3, "year": 2008, "layout": "3室1厅", "area": "112㎡"},
        ],
        "segments": [
            {"label": "90㎡以下", "value": 40},
            {"label": "90-120㎡", "value": 32},
            {"label": "120-144㎡", "value": 18},
            {"label": "144㎡以上", "value": 10},
        ],
    },
}

DEFAULT_CITY = "shenzhen"
DEFAULT_REGION = "南山区"


def get_city_options():
    return [{"key": k, "name": v["name"], "regions": v["regions"]} for k, v in CITIES.items()]
