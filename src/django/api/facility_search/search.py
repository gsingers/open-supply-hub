"""
Run a /map search against the `facilities` index.

One request returns the page of ids, the exact total, the extent of the
whole result set and, when some contributors are anonymised, whether any
result has another contributor (the `anonymised_only` flag). The page is
then hydrated from Postgres by primary key so the response is serialized
by the unchanged FacilityIndexSerializer.
"""
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from api.facility_search.index_definition import read_alias
from api.facility_search.query import (
    build_query,
    build_sort,
    typo_retry_possible,
)
from api.facility_search.ux import facets as facet_counts, relevance
from api.models.facility.facility_index import FacilityIndex

# index.max_result_window: deeper pages stay on Postgres.
MAX_RESULT_WINDOW = 10000

Extent = Tuple[float, float, float, float]


@dataclass
class SearchPlan:
    """
    A query built from request params, ready to run: a request body, or
    (scored search UX) the parameters of a stored search template.
    """
    body: Optional[dict] = None
    template_params: Optional[dict] = None
    # Facets counted in the same search (template only).
    facets: Optional[List[facet_counts.Facet]] = None
    # Postgres retries q approximately when it matches nothing.
    typo_retry: bool = False


@dataclass
class SearchResult:
    total: int
    ids: List[str]
    extent: Optional[Extent]
    has_downloadable: Optional[bool]
    # {os_id: {field: fragment}}; scored searches only.
    highlights: Dict[str, Dict[str, str]] = field(default_factory=dict)
    # Parsed facet counts (search UX), when the plan asked for them.
    facets: Optional[dict] = None


def plan_search(params, sort_by: Optional[str], offset: int, size: int,
                anonymised_ids: Iterable[int] = (),
                facet_request: Optional[facet_counts.FacetRequest] = None,
                ) -> SearchPlan:
    """
    Build the request body, or the template parameters when the search is
    scored or facets are counted with it. Raises UnsupportedQuery.
    """
    aggs = {'extent': {'geo_bounds': {'field': 'location',
                                      'wrap_longitude': False}}}
    anonymised_ids = sorted(anonymised_ids)
    if anonymised_ids:
        # Any bucket left after excluding the anonymised contributors is a
        # result with a real contributor, i.e. a downloadable row.
        aggs['downloadable'] = {'terms': {
            'field': 'contributors_id', 'exclude': anonymised_ids, 'size': 1,
        }}
    typo_retry = typo_retry_possible(params, sort_by)
    if facet_request is not None:
        return SearchPlan(
            template_params=facet_counts.list_template_params(
                params, sort_by, offset, size, aggs, facet_request),
            facets=facet_request.facets, typo_retry=typo_retry)
    if relevance.wants_relevance(params, sort_by):
        return SearchPlan(template_params=relevance.list_template_params(
            params, offset, size, aggs), typo_retry=typo_retry)
    return SearchPlan(typo_retry=typo_retry, body={
        'query': build_query(params),
        'sort': build_sort(sort_by),
        'from': offset,
        'size': size,
        '_source': False,
        'track_total_hits': True,
        'aggs': aggs,
    })


def parse_extent(aggregations: dict) -> Optional[Extent]:
    bounds = aggregations.get('extent', {}).get('bounds')
    if not bounds:
        return None
    top_left, bottom_right = bounds['top_left'], bounds['bottom_right']
    # Same order as PostGIS Extent: (xmin, ymin, xmax, ymax).
    return (top_left['lon'], bottom_right['lat'],
            bottom_right['lon'], top_left['lat'])


def execute(client, plan: SearchPlan, timeout: float) -> SearchResult:
    if plan.template_params is not None:
        response = relevance.execute_template(
            client, read_alias(), plan.template_params, timeout)
    else:
        response = client.search(index=read_alias(), body=plan.body,
                                 request_timeout=timeout)
    aggregations = response.get('aggregations', {})
    facets = None
    if plan.facets is not None:
        facets = facet_counts.parse(response, plan.facets)
        # The list aggregations are nested under the filtered total.
        aggregations = aggregations['_total']
    downloadable = aggregations.get('downloadable')
    return SearchResult(
        total=response['hits']['total']['value'],
        ids=[hit['_id'] for hit in response['hits']['hits']],
        extent=parse_extent(aggregations),
        has_downloadable=(None if downloadable is None
                          else bool(downloadable['buckets'])),
        highlights=relevance.parse_highlights(response['hits']['hits']),
        facets=facets,
    )


# JSON and array columns the list serializer does not read without
# `detail`. For the most-contributed facilities, which the default sort
# puts first, they are tens of KB per row, and decoding them for a page
# of 50 cost far more than the search itself.
HEAVY_LIST_COLUMNS = (
    'contributors',
    'item_sectors',
    'facility_addresses',
    'facility_names',
    'extended_fields',
    'custom_field_info',
    'lists',
)


def hydrate(ids: List[str], detail: bool = True) -> List[FacilityIndex]:
    """
    The FacilityIndex rows for `ids`, in the same order, read the way the
    legacy search reads them (candidates excluded, OSDEV-3243). An id with
    no such row (deleted, or now a candidate, since it was indexed) is
    dropped.
    """
    queryset = FacilityIndex.objects.without_candidates()
    if not detail:
        queryset = queryset.defer(*HEAVY_LIST_COLUMNS)
    rows = queryset.in_bulk(ids)
    return [rows[os_id] for os_id in ids if os_id in rows]


def count_documents(client, timeout: float) -> int:
    return client.count(index=read_alias(), request_timeout=timeout)['count']


def typo_fallback_applies(plan: SearchPlan, result: SearchResult) -> bool:
    """
    Postgres would have retried this no-result `q` approximately, so
    Postgres, not the index, has to answer it (see typo_retry_possible).
    """
    return plan.typo_retry and result.total == 0
