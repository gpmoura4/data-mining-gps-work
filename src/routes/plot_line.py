"""Gera um mapa HTML (folium) de uma linha: rota ida/volta + terminais + pontos limpos.

Uso:
    uv run python -m src.routes.plot_line 247
    uv run python -m src.routes.plot_line 247 --corpus gps.clean_sample --sample 2500

Abre o arquivo HTML impresso no navegador para inspecionar visualmente (US5 / 5.2).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import folium

from src.routes.db import connect

_RJ_CENTER = (-22.92, -43.4)


def _geojson_line_to_latlon(geojson: str) -> list[tuple[float, float]]:
    coords = json.loads(geojson)["coordinates"]   # [[lon,lat], ...]
    return [(lat, lon) for lon, lat in coords]


def build_map(linha: str, corpus: str, sample: int) -> Path:
    with connect() as conn, conn.cursor() as cur:
        # Rotas (ida/volta)
        cur.execute(
            "SELECT sentido, ST_AsGeoJSON(geom), round(comprimento_m::numeric) "
            "FROM gps.line_route WHERE linha = %s ORDER BY sentido",
            (linha,),
        )
        rotas = cur.fetchall()
        if not rotas:
            raise SystemExit(f"[erro] linha {linha!r} não tem rota em gps.line_route")

        # Terminais
        cur.execute(
            "SELECT terminal_id, ST_Y(geom), ST_X(geom), n_paradas "
            "FROM gps.line_terminal WHERE linha = %s ORDER BY terminal_id",
            (linha,),
        )
        terminais = cur.fetchall()

        # Amostra de pontos limpos (corpus), para ver se a rota segue o corredor
        cur.execute(
            f"SELECT latitude, longitude FROM {corpus} "
            "WHERE linha = %s ORDER BY random() LIMIT %s",
            (linha, sample),
        )
        pontos = cur.fetchall()

    m = folium.Map(location=_RJ_CENTER, zoom_start=11, tiles="CartoDB positron")

    # Pontos limpos (fundo)
    fg_pts = folium.FeatureGroup(name=f"pontos limpos (amostra {len(pontos)})")
    for lat, lon in pontos:
        folium.CircleMarker((lat, lon), radius=1, color="#999", opacity=0.4,
                            fill=True, fill_opacity=0.4).add_to(fg_pts)
    fg_pts.add_to(m)

    # Rotas
    cores = {"ida": "#1f77b4", "volta": "#d62728"}
    for sentido, geojson, comp in rotas:
        folium.PolyLine(
            _geojson_line_to_latlon(geojson),
            color=cores.get(sentido, "#2ca02c"), weight=4, opacity=0.9,
            tooltip=f"{sentido} — {comp} m",
        ).add_to(m)

    # Terminais
    for tid, lat, lon, n in terminais:
        folium.Marker(
            (lat, lon), tooltip=f"Terminal {tid} (n_paradas={n})",
            icon=folium.Icon(color="green", icon="flag"),
        ).add_to(m)

    folium.LayerControl().add_to(m)

    out = Path("maps") / f"route_{linha}.html"
    out.parent.mkdir(exist_ok=True)
    m.save(str(out))
    return out.resolve()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("linha")
    ap.add_argument("--corpus", default="gps.clean_sample")
    ap.add_argument("--sample", type=int, default=2500)
    args = ap.parse_args()
    out = build_map(args.linha, args.corpus, args.sample)
    print(f"[ok] mapa salvo: {out}")
    print(f"     abra no navegador:  xdg-open {out}")


if __name__ == "__main__":
    main()
