cmake_minimum_required(VERSION 3.20)

project(NHSE_National_Health_Systems_Simulation_Environment VERSION 0.1.0 LANGUAGES CXX)

add_executable(nhse-cpp main.cpp)
target_compile_features(nhse-cpp PRIVATE cxx_std_17)

if(MSVC)
    target_compile_options(nhse-cpp PRIVATE /W4 /permissive-)
else()
    target_compile_options(nhse-cpp PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow)
endif()

include(CTest)
if(BUILD_TESTING)
    add_test(
        NAME cpp_smoke
        COMMAND nhse-cpp --hours 8 --arrival-rate 6 --service-minutes 35 --capacity 5 --seed 42
    )
    add_test(
        NAME cpp_zero_arrivals
        COMMAND nhse-cpp --hours 4 --arrival-rate 0 --service-minutes 35 --capacity 2 --seed 42
    )
    add_test(
        NAME cpp_rejects_invalid_capacity
        COMMAND nhse-cpp --capacity 0
    )
    add_test(
        NAME cpp_rejects_rounded_fractional_capacity
        COMMAND nhse-cpp --capacity 2.0000000000000001
    )
    add_test(
        NAME cpp_rejects_excessive_expected_arrivals
        COMMAND nhse-cpp --hours 8760 --arrival-rate 1000000
    )
    add_test(
        NAME cpp_rejects_negative_seed
        COMMAND nhse-cpp --seed -1
    )
    add_test(
        NAME cpp_rejects_unknown_option
        COMMAND nhse-cpp --unknown-option value
    )
    set_tests_properties(
        cpp_rejects_invalid_capacity
        cpp_rejects_rounded_fractional_capacity
        cpp_rejects_excessive_expected_arrivals
        cpp_rejects_negative_seed
        cpp_rejects_unknown_option
        PROPERTIES WILL_FAIL TRUE
    )
endif()
