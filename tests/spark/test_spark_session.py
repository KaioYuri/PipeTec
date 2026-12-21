import pytest
from pyspark.sql import SparkSession
from pyspark.sql import functions as F  # noqa: N812 - conventional alias

pytestmark = pytest.mark.spark


def test_spark_aggregates_and_uses_utc(spark: SparkSession) -> None:
    orders = spark.createDataFrame([("a", 10), ("a", 5), ("b", 7)], ["order_id", "amount"])

    totals = {
        row["order_id"]: row["total"]
        for row in orders.groupBy("order_id").agg(F.sum("amount").alias("total")).collect()
    }

    assert totals == {"a": 15, "b": 7}
    assert spark.conf.get("spark.sql.session.timeZone") == "UTC"
