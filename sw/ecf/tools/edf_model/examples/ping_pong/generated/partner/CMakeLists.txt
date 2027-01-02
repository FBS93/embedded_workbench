add_library(partner STATIC src/partner.c src/partner_activities.c)
target_include_directories(partner PUBLIC inc)
target_link_libraries(
  partner
  PUBLIC ping_pong_events
  PRIVATE ping_pong_trace eaf emf
)
