# Seven real fields

Run `pytest tests/test_benchmark.py -q` from the repository root. No internet, local index
or Astrometry.net installation is needed. Each folder pairs an unmodified ESO **Screen**
JPEG with an `expected.json` containing its two source links, full credit, licence, SHA-256,
size, sky position, plate scale, Gaia query and stellar landmarks.

All seven photos are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Keep the full credit visible alongside each image when reusing it. See
[ESO's terms](https://www.eso.org/public/copyright/). The repository's code licence
does not cover the photographs.

| Image | Source and case | Credit |
| --- | --- | --- |
| <img src="eso0844a/eso0844a.jpg" width="120" alt="Omega Centauri"> | [Omega Centauri](https://www.eso.org/public/images/eso0844a/) · Crowded globular cluster | ESO |
| <img src="eso0940a/eso0940a.jpg" width="120" alt="Jewel Box"> | [Jewel Box](https://www.eso.org/public/images/eso0940a/) · Close VLT view, bright stars | ESO/ Y. Beletsky |
| <img src="eso0940b/eso0940b.jpg" width="120" alt="Jewel Box"> | [Jewel Box](https://www.eso.org/public/images/eso0940b/) · Wider view of the same cluster | ESO |
| <img src="eso1205a/eso1205a.jpg" width="120" alt="Helix Nebula"> | [Helix Nebula](https://www.eso.org/public/images/eso1205a/) · Diffuse emission in the near infrared | ESO/VISTA/J. Emerson. Acknowledgment: Cambridge Astronomical Survey Unit |
| <img src="eso1302a/eso1302a.jpg" width="120" alt="47 Tucanae"> | [47 Tucanae](https://www.eso.org/public/images/eso1302a/) · Rotated field with a dense core | ESO/M.-R. Cioni/VISTA Magellanic Cloud survey. Acknowledgment: Cambridge Astronomical Survey Unit |
| <img src="eso1441a/eso1441a.jpg" width="120" alt="Messier 47"> | [Messier 47](https://www.eso.org/public/images/eso1441a/) · Open cluster with clipped stars | ESO |
| <img src="eso9903b/eso9903b.jpg" width="120" alt="NGC 253"> | [NGC 253](https://www.eso.org/public/images/eso9903b/) · Galaxy detail with a steep background gradient | ESO |

## What the test checks

Five fields use the default detector. Each needs at least 30 accepted sources. A high count
alone could come from unrelated peaks, so **at least half** the listed landmarks (and at
least six) must each have a different detection within 3 pixels. The margin allows for
centroid differences on clipped cores. Coordinates are zero-based pixel centres with
the origin at top left, x right and y down.

**Omega Centauri and the wider Jewel Box** test detection before filtering. The default
width estimate can fall back to 4 px on these crowded JPEGs, and the signal-to-noise
cut removes many real stars. For these two we require 30 candidates and apply the same
landmark check to candidates, including rejected ones. We supply the apparent full width
at half maximum (4.7 and 5.7 px). To measure it, average the RGB channels, use the median
background 10–14 px from each landmark and find the half-height crossings on the row and
column through the nearest pixel. Average the two widths, then take the median across
landmarks. Clipping broadens these widths. They describe the JPEGs, not telescope seeing.

The test fits a tangent plane to the matched **measured** centroids and Gaia positions.
AstroIdentify's WCS description must recover normal parity, the scale within 3% and the
centre within 10 arcseconds on the sky. These are regression tolerances. Associations are
supplied, so this checks geometry without making a claim about blind solvability. The
field names are descriptive. These processed images are unsuitable for flux calibration.

## Independent reference measurements

Before testing AstroIdentify, I measured the JPEGs separately and matched bright peaks to
[Gaia DR3 at IRSA](https://irsa.ipac.caltech.edu/Missions/gaia.html). The landmarks and sky
references were fixed before any detector run. To check the positions independently, use
the stored ADQL at [IRSA TAP](https://irsa.ipac.caltech.edu/TAP/), look up the string
`source_id` values, and fit a TAN projection to the listed x, y and ICRS coordinates.
Evaluate it at `((width - 1)/2, (height - 1)/2)`. The embedded reference pixel need not
be the centre. Even after accounting for that, the wide Jewel Box needed a vertical
correction of about 44 pixels.

1. Seed each search from the embedded AVM reference pixel, dimensions, scale and sky
   position. Search a cone slightly larger than the footprint for the brightest 650
   sources in G. Use catalogue coordinates as published, without proper-motion
   propagation. The image dates vary and individual stars can move or blend.
2. Find local maxima of the mean RGB plane after Gaussian smoothing (sigma 1.15 px)
   in 17 × 17 windows. Keep prominent peaks above their local border level. Measure
   each centroid on the unsmoothed 9 × 9 core with positive weights above that level
   plus 24% of the smoothed prominence. Keep up to 2,800 peaks per image.
3. Try the AVM rotation and zero. Vote for the most common positional offset in
   2-pixel bins using the first 200 bright catalogue stars near the frame. Refine
   a six-parameter affine correction to the projected coordinates, fitting nearest
   distinct peaks within 5, 3, 2, 1.5 and 1.2 px in succession.
4. Count unique matches within 1 px in that bright sample and among the remaining
   stars. As a control, move the remaining predictions 29 px right. The table gives
   those three counts and the median residual of the unshifted matches. The final
   column is the subset retained for tests, up to four well-separated, isolated
   landmarks per quadrant with residuals under 0.85 px. The counts show why 30 is a
   conservative floor. They are neither complete star counts nor pipeline outputs.

| Reference | Bright | Remaining | Shifted | Median (px) | Landmarks |
| --- | ---: | ---: | ---: | ---: | ---: |
| [eso0844a](eso0844a/expected.json) | 94 | 135 | 0 | 0.31 | 16 |
| [eso0940a](eso0940a/expected.json) | 154 | 240 | 2 | 0.11 | 16 |
| [eso0940b](eso0940b/expected.json) | 136 | 217 | 2 | 0.21 | 16 |
| [eso1205a](eso1205a/expected.json) | 130 | 183 | 0 | 0.15 | 16 |
| [eso1302a](eso1302a/expected.json) | 95 | 133 | 0 | 0.17 | 16 |
| [eso1441a](eso1441a/expected.json) | 148 | 197 | 2 | 0.12 | 16 |
| [eso9903b](eso9903b/expected.json) | 42 | 44 | 0 | 0.48 | 11 |

## Catalogue credits

**ESA/Gaia/DPAC**. The European Space Agency's [Gaia mission](https://www.cosmos.esa.int/gaia)
supplied the catalogue. The [Data Processing and Analysis Consortium](https://www.cosmos.esa.int/web/gaia/dpac/consortium)
processed it with funding from national institutions participating in the Gaia Multilateral
Agreement. See [Gaia's credit instructions](https://gea.esac.esa.int/archive/documentation/GDR3/Miscellaneous/sec_credit_and_citation_instructions/),
Gaia Collaboration [2016](https://doi.org/10.1051/0004-6361/201629272),
[2021](https://doi.org/10.1051/0004-6361/202039657) and
[2023](https://doi.org/10.1051/0004-6361/202243940), and
[Lindegren et al. 2021](https://doi.org/10.1051/0004-6361/202039709) for the astrometry.

The [NASA/IPAC Infrared Science Archive](https://irsa.ipac.caltech.edu/ack.html) provided
catalogue access. NASA funds the archive and the California Institute of Technology
operates it.
