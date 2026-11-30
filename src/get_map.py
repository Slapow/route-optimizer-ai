"""
get_map.py - download real road data from OpenStreetMap and save it as a
routable graph that the rest of the project (A*, distance matrix, optimizer,
frontend) can load.

Run from the project root:
    python src/get_map.py
"""
import os

import osmnx as ox

# Study area as a bounding box. Agree on it with the group and reuse the SAME
# numbers when clipping the OSRM data, so both cover identical roads.
WEST, SOUTH, EAST, NORTH = -83.65, 41.60, -83.45, 41.72
PLACE = f"bbox {WEST},{SOUTH},{EAST},{NORTH}"

OUT_PATH = os.path.join("data", "graph.graphml")


def build_graph():
    """Download the drivable road network and prepare it for routing."""
    # OSMnx 2.x takes bbox=(left, bottom, right, top).
    # On OSMnx 1.x use: ox.graph_from_bbox(NORTH, SOUTH, EAST, WEST, ...)
    G = ox.graph_from_bbox(
        bbox=(WEST, SOUTH, EAST, NORTH), network_type="drive"
    )

    # Adds 'speed_kph' and 'travel_time' (seconds) to every edge.
    # Each edge already has 'length' in meters.
    G = ox.add_edge_speeds(G)
    G = ox.add_edge_travel_times(G)

    # Keep only the part of the map where every node can reach every other
    # node. Otherwise some start/end pairs have no route and break benchmarks.
    G = ox.truncate.largest_component(G, strongly=True)
    return G


def save_graph(G, path=OUT_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ox.save_graphml(G, path)


def load_graph(path=OUT_PATH):
    """Other modules call this instead of re-downloading the map."""
    return ox.load_graphml(path)


def nearest_node(G, lat, lon):
    """Snap a (lat, lon) point to the closest graph node ID."""
    return ox.nearest_nodes(G, X=lon, Y=lat)


def node_coords(G, node):
    """Return (lat, lon) for a node ID, e.g. to draw a route on a map."""
    return G.nodes[node]["y"], G.nodes[node]["x"]


if __name__ == "__main__":
    print(f"Downloading road network for: {PLACE}")
    graph = build_graph()
    save_graph(graph)
    print(f"Nodes: {graph.number_of_nodes()}  Edges: {graph.number_of_edges()}")
    print(f"Saved to {OUT_PATH}")
