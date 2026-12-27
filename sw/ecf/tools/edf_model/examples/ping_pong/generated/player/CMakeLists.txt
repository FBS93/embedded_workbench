add_library(
  player
  STATIC
  src/player.c
  src/player_activities.c
  src/player_functions.c
)
target_include_directories(player PUBLIC inc)
target_link_libraries(player PUBLIC ping_pong_events PRIVATE eaf emf)
