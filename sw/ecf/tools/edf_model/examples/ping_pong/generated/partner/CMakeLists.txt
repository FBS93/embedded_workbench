add_library(partner STATIC src/partner.c src/partner_functions.c)
target_include_directories(partner PUBLIC inc)
target_link_libraries(partner PUBLIC ping_pong_events PRIVATE eaf emf)
