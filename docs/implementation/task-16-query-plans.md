# Task 16: query plans on 50,000 transactions (T-IDX-1)

Raw output of `tests/perf/run_perf.py` on 2026-12-15 (see [task-16-concurrency-and-performance.md](task-16-concurrency-and-performance.md) for the set-up). Each block is `EXPLAIN (ANALYZE, BUFFERS)` of a SELECT on `ledger_entries` that the app ran for the named request, captured with its real parameters. A request with a count and a page shows two blocks.

### account balance

```
GroupAggregate  (cost=393.95..1651.12 rows=1 width=48) (actual time=4.012..4.015 rows=1 loops=1)
  Buffers: shared hit=1051
  ->  Bitmap Heap Scan on ledger_entries  (cost=393.95..1556.72 rows=12585 width=29) (actual time=0.594..2.621 rows=12906 loops=1)
        Recheck Cond: (account_id = '6752ccdc-e303-480e-b4ba-2ef1b4ebd3cb'::uuid)
        Filter: (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid)
        Heap Blocks: exact=974
        Buffers: shared hit=1051
        ->  Bitmap Index Scan on ix_ledger_entries_account_id  (cost=0.00..390.80 rows=12585 width=0) (actual time=0.511..0.512 rows=12906 loops=1)
              Index Cond: (account_id = '6752ccdc-e303-480e-b4ba-2ef1b4ebd3cb'::uuid)
              Buffers: shared hit=77
Planning Time: 0.157 ms
Execution Time: 4.123 ms
```

### account list

```
HashAggregate  (cost=2205.98..2206.03 rows=4 width=48) (actual time=11.650..11.652 rows=4 loops=1)
  Group Key: account_id
  Batches: 1  Memory Usage: 24kB
  Buffers: shared hit=974
  ->  Seq Scan on ledger_entries  (cost=0.00..1859.92 rows=34606 width=29) (actual time=0.015..4.919 rows=50609 loops=1)
        Filter: ((user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (account_id = ANY ('{6752ccdc-e303-480e-b4ba-2ef1b4ebd3cb,0d5f3f99-6272-47b6-926c-95620daac763,fad071fa-1b6b-4ef3-aa5d-cb23bbc45f9a,9959bf16-06a9-45ef-ab46-1e284182ca7a}'::uuid[])))
        Buffers: shared hit=974
Planning Time: 0.117 ms
Execution Time: 11.696 ms
```

### transactions, first page

```
Aggregate  (cost=1733.36..1733.37 rows=1 width=8) (actual time=6.636..6.638 rows=1 loops=1)
  Buffers: shared hit=974
  ->  Seq Scan on ledger_entries  (cost=0.00..1606.80 rows=50624 width=0) (actual time=0.010..5.011 rows=50203 loops=1)
        Filter: ((transfer_id IS NULL) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid))
        Rows Removed by Filter: 406
        Buffers: shared hit=974
Planning Time: 0.091 ms
Execution Time: 6.668 ms
```

### transactions, first page

```
Limit  (cost=0.41..2.66 rows=20 width=159) (actual time=0.015..0.036 rows=20 loops=1)
  Buffers: shared hit=23
  ->  Index Scan using ix_ledger_entries_txn_list on ledger_entries  (cost=0.41..5693.49 rows=50624 width=159) (actual time=0.014..0.034 rows=20 loops=1)
        Index Cond: (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid)
        Buffers: shared hit=23
Planning Time: 0.107 ms
Execution Time: 0.046 ms
```

### transactions, date range

```
Aggregate  (cost=1108.84..1108.85 rows=1 width=8) (actual time=0.309..0.309 rows=1 loops=1)
  Buffers: shared hit=106
  ->  Bitmap Heap Scan on ledger_entries  (cost=70.01..1106.18 rows=1066 width=0) (actual time=0.081..0.261 rows=1237 loops=1)
        Recheck Cond: ((user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (entry_date >= '2026-12-01'::date) AND (entry_date <= '2026-12-31'::date) AND (transfer_id IS NULL))
        Heap Blocks: exact=90
        Buffers: shared hit=106
        ->  Bitmap Index Scan on ix_ledger_entries_txn_list  (cost=0.00..69.74 rows=1066 width=0) (actual time=0.070..0.070 rows=1237 loops=1)
              Index Cond: ((user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (entry_date >= '2026-12-01'::date) AND (entry_date <= '2026-12-31'::date))
              Buffers: shared hit=16
Planning Time: 0.113 ms
Execution Time: 0.345 ms
```

### transactions, date range

```
Limit  (cost=0.41..24.79 rows=20 width=159) (actual time=0.039..0.088 rows=20 loops=1)
  Buffers: shared hit=23
  ->  Index Scan using ix_ledger_entries_txn_list on ledger_entries  (cost=0.41..1299.65 rows=1066 width=159) (actual time=0.037..0.085 rows=20 loops=1)
        Index Cond: ((user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (entry_date >= '2026-12-01'::date) AND (entry_date <= '2026-12-31'::date))
        Buffers: shared hit=23
Planning Time: 0.144 ms
Execution Time: 0.121 ms
```

### transactions, account and type

```
Aggregate  (cost=1612.78..1612.79 rows=1 width=8) (actual time=3.805..3.807 rows=1 loops=1)
  Buffers: shared hit=1051
  ->  Bitmap Heap Scan on ledger_entries  (cost=393.32..1587.56 rows=10087 width=0) (actual time=0.787..3.495 rows=10203 loops=1)
        Recheck Cond: (account_id = '6752ccdc-e303-480e-b4ba-2ef1b4ebd3cb'::uuid)
        Filter: ((transfer_id IS NULL) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (kind = 'expense'::text))
        Rows Removed by Filter: 2703
        Heap Blocks: exact=974
        Buffers: shared hit=1051
        ->  Bitmap Index Scan on ix_ledger_entries_account_id  (cost=0.00..390.80 rows=12585 width=0) (actual time=0.704..0.704 rows=12906 loops=1)
              Index Cond: (account_id = '6752ccdc-e303-480e-b4ba-2ef1b4ebd3cb'::uuid)
              Buffers: shared hit=77
Planning Time: 0.108 ms
Execution Time: 3.865 ms
```

### transactions, account and type

```
Limit  (cost=0.41..12.20 rows=20 width=159) (actual time=0.128..0.142 rows=20 loops=1)
  Buffers: shared hit=185
  ->  Index Scan using ix_ledger_entries_txn_list on ledger_entries  (cost=0.41..5946.61 rows=10087 width=159) (actual time=0.127..0.140 rows=20 loops=1)
        Index Cond: (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid)
        Filter: ((account_id = '6752ccdc-e303-480e-b4ba-2ef1b4ebd3cb'::uuid) AND (kind = 'expense'::text))
        Rows Removed by Filter: 161
        Buffers: shared hit=185
Planning Time: 0.132 ms
Execution Time: 0.155 ms
```

### transactions, category and amount

```
Aggregate  (cost=2002.61..2002.62 rows=1 width=8) (actual time=6.173..6.174 rows=1 loops=1)
  Buffers: shared hit=974
  ->  Seq Scan on ledger_entries  (cost=0.00..1986.48 rows=6453 width=0) (actual time=0.011..5.974 rows=6390 loops=1)
        Filter: ((transfer_id IS NULL) AND (amount >= 100.00) AND (amount <= 900.00) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (category_id = '00000000-0000-4000-8000-000000000101'::uuid))
        Rows Removed by Filter: 44219
        Buffers: shared hit=974
Planning Time: 0.108 ms
Execution Time: 6.195 ms
```

### transactions, category and amount

```
Limit  (cost=0.41..19.24 rows=20 width=159) (actual time=0.107..0.136 rows=20 loops=1)
  Buffers: shared hit=155
  ->  Index Scan using ix_ledger_entries_txn_list on ledger_entries  (cost=0.41..6073.17 rows=6453 width=159) (actual time=0.106..0.134 rows=20 loops=1)
        Index Cond: (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid)
        Filter: ((amount >= 100.00) AND (amount <= 900.00) AND (category_id = '00000000-0000-4000-8000-000000000101'::uuid))
        Rows Removed by Filter: 131
        Buffers: shared hit=155
Planning Time: 0.110 ms
Execution Time: 0.148 ms
```

### transactions, sort by amount

```
Aggregate  (cost=1733.36..1733.37 rows=1 width=8) (actual time=6.070..6.071 rows=1 loops=1)
  Buffers: shared hit=974
  ->  Seq Scan on ledger_entries  (cost=0.00..1606.80 rows=50624 width=0) (actual time=0.009..4.583 rows=50203 loops=1)
        Filter: ((transfer_id IS NULL) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid))
        Rows Removed by Filter: 406
        Buffers: shared hit=974
Planning Time: 0.101 ms
Execution Time: 6.091 ms
```

### transactions, sort by amount

```
Limit  (cost=2953.89..2953.94 rows=20 width=159) (actual time=8.010..8.013 rows=20 loops=1)
  Buffers: shared hit=974
  ->  Sort  (cost=2953.89..3080.45 rows=50624 width=159) (actual time=8.007..8.008 rows=20 loops=1)
        Sort Key: amount DESC, id
        Sort Method: top-N heapsort  Memory: 33kB
        Buffers: shared hit=974
        ->  Seq Scan on ledger_entries  (cost=0.00..1606.80 rows=50624 width=159) (actual time=0.013..4.654 rows=50203 loops=1)
              Filter: ((transfer_id IS NULL) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid))
              Rows Removed by Filter: 406
              Buffers: shared hit=974
Planning Time: 0.159 ms
Execution Time: 8.036 ms
```

### transactions, text search

```
Aggregate  (cost=1734.64..1734.65 rows=1 width=8) (actual time=16.506..16.508 rows=1 loops=1)
  Buffers: shared hit=974
  ->  Seq Scan on ledger_entries  (cost=0.00..1733.36 rows=511 width=0) (actual time=0.165..16.495 rows=111 loops=1)
        Filter: ((transfer_id IS NULL) AND (description ~~* '%item 499%'::text) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid))
        Rows Removed by Filter: 50498
        Buffers: shared hit=974
Planning Time: 0.128 ms
Execution Time: 16.533 ms
```

### transactions, text search

```
Limit  (cost=0.41..228.19 rows=20 width=159) (actual time=9.412..10.065 rows=20 loops=1)
  Buffers: shared hit=19725
  ->  Index Scan using ix_ledger_entries_txn_list on ledger_entries  (cost=0.41..5820.05 rows=511 width=159) (actual time=9.408..10.058 rows=20 loops=1)
        Index Cond: (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid)
        Filter: (description ~~* '%item 499%'::text)
        Rows Removed by Filter: 19500
        Buffers: shared hit=19725
Planning Time: 0.124 ms
Execution Time: 10.085 ms
```

### report: summary (year)

```
Sort  (cost=2244.36..2244.36 rows=1 width=68) (actual time=9.522..9.524 rows=1 loops=1)
  Sort Key: currency
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=974
  ->  HashAggregate  (cost=2244.33..2244.35 rows=1 width=68) (actual time=9.511..9.513 rows=1 loops=1)
        Group Key: currency
        Batches: 1  Memory Usage: 24kB
        Buffers: shared hit=974
        ->  Seq Scan on ledger_entries  (cost=0.00..1986.48 rows=20628 width=17) (actual time=0.013..5.912 rows=24283 loops=1)
              Filter: ((kind = ANY ('{income,expense}'::text[])) AND (entry_date >= '2026-01-01'::date) AND (entry_date <= '2026-12-31'::date) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid))
              Rows Removed by Filter: 26326
              Buffers: shared hit=974
Planning Time: 0.138 ms
Execution Time: 9.557 ms
```

### report: spending by category (year)

```
GroupAggregate  (cost=2237.10..2237.14 rows=2 width=36) (actual time=9.775..9.777 rows=1 loops=1)
  Group Key: anon_1.currency
  Buffers: shared hit=974
  ->  Sort  (cost=2237.10..2237.11 rows=2 width=36) (actual time=9.771..9.773 rows=1 loops=1)
        Sort Key: anon_1.currency
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=974
        ->  Subquery Scan on anon_1  (cost=2237.05..2237.09 rows=2 width=36) (actual time=9.762..9.764 rows=1 loops=1)
              Buffers: shared hit=974
              ->  HashAggregate  (cost=2237.05..2237.07 rows=2 width=52) (actual time=9.760..9.761 rows=1 loops=1)
                    Group Key: ledger_entries.currency, ledger_entries.category_id
                    Batches: 1  Memory Usage: 24kB
                    Buffers: shared hit=974
                    ->  Seq Scan on ledger_entries  (cost=0.00..2113.04 rows=16534 width=26) (actual time=0.010..6.744 rows=19454 loops=1)
                          Filter: ((kind = ANY ('{income,expense}'::text[])) AND (entry_date >= '2026-01-01'::date) AND (entry_date <= '2026-12-31'::date) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (kind = 'expense'::text))
                          Rows Removed by Filter: 31155
                          Buffers: shared hit=974
Planning:
  Buffers: shared hit=6
Planning Time: 0.233 ms
Execution Time: 9.831 ms
```

### report: spending by category (year)

```
Aggregate  (cost=2195.76..2195.77 rows=1 width=8) (actual time=8.208..8.210 rows=1 loops=1)
  Buffers: shared hit=974
  ->  HashAggregate  (cost=2195.71..2195.73 rows=2 width=52) (actual time=8.199..8.201 rows=1 loops=1)
        Group Key: ledger_entries.currency, ledger_entries.category_id
        Batches: 1  Memory Usage: 24kB
        Buffers: shared hit=974
        ->  Seq Scan on ledger_entries  (cost=0.00..2113.04 rows=16534 width=20) (actual time=0.006..6.135 rows=19454 loops=1)
              Filter: ((kind = ANY ('{income,expense}'::text[])) AND (entry_date >= '2026-01-01'::date) AND (entry_date <= '2026-12-31'::date) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (kind = 'expense'::text))
              Rows Removed by Filter: 31155
              Buffers: shared hit=974
Planning:
  Buffers: shared hit=6
Planning Time: 0.208 ms
Execution Time: 8.233 ms
```

### report: spending by category (year)

```
Limit  (cost=2238.26..2238.27 rows=2 width=61) (actual time=8.552..8.555 rows=1 loops=1)
  Buffers: shared hit=975
  ->  Sort  (cost=2238.26..2238.27 rows=2 width=61) (actual time=8.551..8.553 rows=1 loops=1)
        Sort Key: ledger_entries.currency, (sum(ledger_entries.amount)) DESC, ledger_entries.category_id
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=975
        ->  Hash Join  (cost=2237.10..2238.25 rows=2 width=61) (actual time=8.526..8.529 rows=1 loops=1)
              Hash Cond: (categories.id = ledger_entries.category_id)
              Buffers: shared hit=975
              ->  Seq Scan on categories  (cost=0.00..1.10 rows=10 width=25) (actual time=0.004..0.005 rows=10 loops=1)
                    Buffers: shared hit=1
              ->  Hash  (cost=2237.07..2237.07 rows=2 width=52) (actual time=8.505..8.506 rows=1 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=974
                    ->  HashAggregate  (cost=2237.05..2237.07 rows=2 width=52) (actual time=8.488..8.488 rows=1 loops=1)
                          Group Key: ledger_entries.currency, ledger_entries.category_id
                          Batches: 1  Memory Usage: 24kB
                          Buffers: shared hit=974
                          ->  Seq Scan on ledger_entries  (cost=0.00..2113.04 rows=16534 width=26) (actual time=0.005..5.830 rows=19454 loops=1)
                                Filter: ((kind = ANY ('{income,expense}'::text[])) AND (entry_date >= '2026-01-01'::date) AND (entry_date <= '2026-12-31'::date) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (kind = 'expense'::text))
                                Rows Removed by Filter: 31155
                                Buffers: shared hit=974
Planning:
  Buffers: shared hit=6
Planning Time: 0.246 ms
Execution Time: 8.599 ms
```

### report: monthly trend (12)

```
HashAggregate  (cost=2450.61..2467.04 rows=730 width=72) (actual time=13.290..13.298 rows=12 loops=1)
  Group Key: currency, (date_trunc('month'::text, (entry_date)::timestamp with time zone))::date
  Batches: 1  Memory Usage: 57kB
  Buffers: shared hit=974
  ->  Seq Scan on ledger_entries  (cost=0.00..2141.19 rows=20628 width=21) (actual time=0.014..9.205 rows=24283 loops=1)
        Filter: ((kind = ANY ('{income,expense}'::text[])) AND (entry_date >= '2026-01-01'::date) AND (entry_date <= '2026-12-31'::date) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid))
        Rows Removed by Filter: 26326
        Buffers: shared hit=974
Planning Time: 0.116 ms
Execution Time: 13.322 ms
```

### report: balances

```
HashAggregate  (cost=2205.98..2206.03 rows=4 width=48) (actual time=11.752..11.754 rows=4 loops=1)
  Group Key: account_id
  Batches: 1  Memory Usage: 24kB
  Buffers: shared hit=974
  ->  Seq Scan on ledger_entries  (cost=0.00..1859.92 rows=34606 width=29) (actual time=0.010..4.825 rows=50609 loops=1)
        Filter: ((user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (account_id = ANY ('{6752ccdc-e303-480e-b4ba-2ef1b4ebd3cb,0d5f3f99-6272-47b6-926c-95620daac763,fad071fa-1b6b-4ef3-aa5d-cb23bbc45f9a,9959bf16-06a9-45ef-ab46-1e284182ca7a}'::uuid[])))
        Buffers: shared hit=974
Planning Time: 0.124 ms
Execution Time: 11.781 ms
```

### dashboard

```
HashAggregate  (cost=2205.98..2206.03 rows=4 width=48) (actual time=11.847..11.850 rows=4 loops=1)
  Group Key: account_id
  Batches: 1  Memory Usage: 24kB
  Buffers: shared hit=974
  ->  Seq Scan on ledger_entries  (cost=0.00..1859.92 rows=34606 width=29) (actual time=0.013..4.872 rows=50609 loops=1)
        Filter: ((user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid) AND (account_id = ANY ('{6752ccdc-e303-480e-b4ba-2ef1b4ebd3cb,0d5f3f99-6272-47b6-926c-95620daac763,fad071fa-1b6b-4ef3-aa5d-cb23bbc45f9a,9959bf16-06a9-45ef-ab46-1e284182ca7a}'::uuid[])))
        Buffers: shared hit=974
Planning Time: 0.131 ms
Execution Time: 11.879 ms
```

### dashboard

```
Sort  (cost=1997.71..1997.71 rows=1 width=68) (actual time=5.019..5.051 rows=1 loops=1)
  Sort Key: currency
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=974
  ->  HashAggregate  (cost=1997.68..1997.70 rows=1 width=68) (actual time=5.011..5.013 rows=1 loops=1)
        Group Key: currency
        Batches: 1  Memory Usage: 24kB
        Buffers: shared hit=974
        ->  Seq Scan on ledger_entries  (cost=0.00..1986.48 rows=896 width=17) (actual time=0.007..4.798 rows=1237 loops=1)
              Filter: ((kind = ANY ('{income,expense}'::text[])) AND (entry_date >= '2026-12-01'::date) AND (entry_date <= '2026-12-31'::date) AND (user_id = 'a30a6549-209d-45f2-8cea-db3b9eb2bfee'::uuid))
              Rows Removed by Filter: 49372
              Buffers: shared hit=974
Planning Time: 0.131 ms
Execution Time: 5.087 ms
```


