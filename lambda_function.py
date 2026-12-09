import json
import os
import random
import string
import urllib.parse
from decimal import Decimal
import boto3

dynamodb = boto3.resource("dynamodb")
TABLE_NAME = os.environ.get("TABLE_NAME", "UrlShortenerTable")
table = dynamodb.Table(TABLE_NAME)


def generate_code(length=6):
    chars = string.ascii_letters + string.digits
    return "".join(random.choices(chars, k=length))


def lambda_handler(event, context):
    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or "GET"
    )
    raw_path = event.get("rawPath") or event.get("path") or "/"
    path = raw_path.strip("/")
    parts = [p for p in path.split("/") if p]

    # 1) URL Kısaltma: POST /shorten veya POST /
    if method == "POST":
        try:
            body = json.loads(event.get("body") or "{}")
        except json.JSONDecodeError:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Gecersiz JSON govdesi"}),
            }

        long_url = (body.get("url") or "").strip()
        if not long_url:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "url alani zorunludur"}),
            }

        if not long_url.startswith(("http://", "https://")):
            long_url = "https://" + long_url

        short_code = generate_code()
        while "Item" in table.get_item(Key={"short_code": short_code}):
            short_code = generate_code()

        table.put_item(
            Item={
                "short_code": short_code,
                "long_url": long_url,
                "clicks": 0,
            }
        )

        host = (event.get("headers") or {}).get("host", "")
        stage = event.get("requestContext", {}).get("stage", "")
        base_url = f"https://{host}" + (f"/{stage}" if stage and stage != "$default" else "")

        return {
            "statusCode": 201,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(
                {
                    "short_code": short_code,
                    "short_url": f"{base_url}/{short_code}",
                    "stats_url": f"{base_url}/stats/{short_code}",
                    "long_url": long_url,
                    "clicks": 0,
                }
            ),
        }

    # 2) Tıklanma İstatistiği Sorgulama: GET /stats/{code}
    if method == "GET" and len(parts) >= 2 and parts[-2] == "stats":
        code = urllib.parse.unquote(parts[-1])
        res = table.get_item(Key={"short_code": code})
        item = res.get("Item")

        if not item:
            return {
                "statusCode": 404,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Kisa kod bulunamadi"}),
            }

        clicks = item.get("clicks", 0)
        if isinstance(clicks, Decimal):
            clicks = int(clicks)

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(
                {
                    "short_code": item["short_code"],
                    "long_url": item["long_url"],
                    "clicks": clicks,
                }
            ),
        }

    # 3) Yönlendirme ve Tıklama Sayacı: GET /{code}
    if method == "GET" and parts and parts[-1] != "shorten":
        code = urllib.parse.unquote(parts[-1])
        res = table.get_item(Key={"short_code": code})
        item = res.get("Item")

        if not item:
            return {
                "statusCode": 404,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Kisa kod bulunamadi"}),
            }

        table.update_item(
            Key={"short_code": code},
            UpdateExpression="SET clicks = if_not_exists(clicks, :zero) + :inc",
            ExpressionAttributeValues={":inc": 1, ":zero": 0},
        )

        return {
            "statusCode": 302,
            "headers": {"Location": item["long_url"]},
        }

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(
            {
                "message": "Serverless URL Shortener aktif",
                "usage": "POST /shorten ile {'url': 'https://...'} gonderin, GET /{short_code} ile yonlenin, GET /stats/{short_code} ile istatistik gorun.",
            }
        ),
    }