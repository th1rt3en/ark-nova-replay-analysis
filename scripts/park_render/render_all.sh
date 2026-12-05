set -e
mkdir -p out
python3 scene_books.py 8 out/books_main main
for k in 0 1 2 3 4 5 6 7; do python3 scene_books.py 8 out/books_rib_$k ribbon $(python3 -c "print($k/8)"); done
python3 scene_well.py 8 out/well_main main
python3 scene_well.py 8 out/well_bucket bucket
python3 scene_studio.py 8 out/studio_main
python3 scene_obs.py 8 out/obs_main main
for k in 0 1 2 3 4 5 6 7; do python3 scene_obs.py 8 out/obs_rotor_$k rotor $(python3 -c "print($k/8)"); python3 scene_obs.py 8 out/obs_flag_$k flag $(python3 -c "print($k/8)"); done
for k in 0 1 2 3 4 5; do python3 scene_obs.py 8 out/obs_tele_$k tele $(python3 -c "print($k/5)"); done
