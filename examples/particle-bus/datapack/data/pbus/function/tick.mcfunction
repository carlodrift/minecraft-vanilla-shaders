# Every tick, 40 tiny pure blue dust particles around each player's eyes, for that player only (force @s).
# A particle is drawn only when its position is in view: with 40 in random directions (offset 0.5,
# Gaussian), at least one nearly always is. Scale 0.1: they last 1 to 4 ticks.
execute as @a at @s anchored eyes positioned ^ ^ ^ run particle minecraft:dust{color:[0.0,0.0,1.0],scale:0.1} ~ ~ ~ 0.5 0.5 0.5 0 40 force @s
