#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <deque>
#include <iomanip>
#include <iostream>
#include <limits>
#include <queue>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
constexpr double kMaxHours = 8760.0;
constexpr double kMaxExpectedArrivals = 100000.0;
constexpr std::size_t kMaxCapacity = 10000;
constexpr std::size_t kMaxSimulatedArrivals = 250000;

struct Options {
    double hours = 24.0;
    double arrival_rate_per_hour = 12.0;
    double service_time_minutes = 45.0;
    std::size_t capacity = 12;
    std::uint64_t seed = 20261223;
};

struct Event {
    double time;
    int type;  // Completion events (0) are processed before arrivals (1).
    std::uint64_t sequence;
};

struct EventLater {
    bool operator()(const Event& left, const Event& right) const {
        if (left.time != right.time) {
            return left.time > right.time;
        }
        if (left.type != right.type) {
            return left.type > right.type;
        }
        return left.sequence > right.sequence;
    }
};

struct Metrics {
    std::size_t arrivals = 0;
    std::size_t completed = 0;
    std::size_t patients_waited = 0;
    double total_wait_minutes = 0.0;
    double mean_wait_minutes = 0.0;
    double p95_wait_minutes = 0.0;
    std::size_t max_queue_length = 0;
    double busy_minutes_in_window = 0.0;
    double capacity_utilization = 0.0;
    double throughput_per_hour = 0.0;
    double drain_time_minutes = 0.0;
};

[[noreturn]] void usage_error(const std::string& message) {
    throw std::invalid_argument(message + "\nUse --help to see supported options.");
}

double parse_double(const std::string& value, const std::string& option) {
    std::size_t consumed = 0;
    double parsed = 0.0;
    try {
        parsed = std::stod(value, &consumed);
    } catch (const std::exception&) {
        usage_error(option + " requires a numeric value.");
    }
    if (consumed != value.size() || !std::isfinite(parsed)) {
        usage_error(option + " requires a finite numeric value.");
    }
    return parsed;
}

std::uint64_t parse_seed(const std::string& value) {
    if (value.empty() || value.front() == '-') {
        usage_error("--seed requires a non-negative integer.");
    }
    std::size_t consumed = 0;
    unsigned long long parsed = 0;
    try {
        parsed = std::stoull(value, &consumed);
    } catch (const std::exception&) {
        usage_error("--seed requires a non-negative integer.");
    }
    if (consumed != value.size() || parsed > static_cast<unsigned long long>(std::numeric_limits<std::int64_t>::max())) {
        usage_error("--seed must be between 0 and 9223372036854775807.");
    }
    return static_cast<std::uint64_t>(parsed);
}

std::size_t parse_capacity(const std::string& value) {
    if (value.empty() || !std::all_of(value.begin(), value.end(), [](unsigned char character) {
            return character >= '0' && character <= '9';
        })) {
        usage_error("--capacity must be an integer from 1 to 10000.");
    }
    std::size_t consumed = 0;
    unsigned long long parsed = 0;
    try {
        parsed = std::stoull(value, &consumed);
    } catch (const std::exception&) {
        usage_error("--capacity must be an integer from 1 to 10000.");
    }
    if (consumed != value.size() || parsed < 1 || parsed > kMaxCapacity) {
        usage_error("--capacity must be an integer from 1 to 10000.");
    }
    return static_cast<std::size_t>(parsed);
}

void print_usage(std::ostream& output) {
    output << "NHSE single-facility aggregate simulation\n"
           << "Usage: nhse-cpp [options]\n\n"
           << "Options:\n"
           << "  --hours VALUE             Arrival-window duration (0, 8760] hours; default 24\n"
           << "  --arrival-rate VALUE      Mean arrivals per hour; default 12\n"
           << "  --service-minutes VALUE  Mean service duration; default 45 minutes\n"
           << "  --capacity VALUE          Parallel service capacity, integer 1..10000; default 12\n"
           << "  --seed VALUE              Non-negative random seed; default 20261223\n"
           << "  --help                    Show this help message\n";
}

Options parse_options(int argc, char* argv[]) {
    Options options;
    for (int index = 1; index < argc; ++index) {
        const std::string argument(argv[index]);
        if (argument == "--help") {
            print_usage(std::cout);
            std::exit(0);
        }
        if (index + 1 >= argc) {
            usage_error("Missing value for " + argument + ".");
        }
        const std::string value(argv[++index]);
        if (argument == "--hours") {
            options.hours = parse_double(value, argument);
        } else if (argument == "--arrival-rate") {
            options.arrival_rate_per_hour = parse_double(value, argument);
        } else if (argument == "--service-minutes") {
            options.service_time_minutes = parse_double(value, argument);
        } else if (argument == "--capacity") {
            options.capacity = parse_capacity(value);
        } else if (argument == "--seed") {
            options.seed = parse_seed(value);
        } else {
            usage_error("Unknown option: " + argument + ".");
        }
    }

    if (options.hours <= 0.0 || options.hours > kMaxHours) {
        usage_error("--hours must be greater than 0 and at most 8760.");
    }
    if (options.arrival_rate_per_hour < 0.0 || options.arrival_rate_per_hour > 1000000.0) {
        usage_error("--arrival-rate must be between 0 and 1000000.");
    }
    if (options.service_time_minutes <= 0.0 || options.service_time_minutes > 10080.0) {
        usage_error("--service-minutes must be greater than 0 and at most 10080.");
    }
    if (options.arrival_rate_per_hour * options.hours > kMaxExpectedArrivals) {
        usage_error("Expected arrivals exceed the safety limit of 100000; reduce the rate or duration.");
    }
    return options;
}

Metrics simulate(const Options& options) {
    Metrics metrics;
    const double horizon_minutes = options.hours * 60.0;
    if (options.arrival_rate_per_hour == 0.0) {
        return metrics;
    }

    std::mt19937_64 arrival_engine(options.seed);
    std::mt19937_64 service_engine(options.seed ^ 0x9E3779B97F4A7C15ULL);
    std::exponential_distribution<double> arrival_distribution(options.arrival_rate_per_hour / 60.0);
    std::exponential_distribution<double> service_distribution(1.0 / options.service_time_minutes);
    std::priority_queue<Event, std::vector<Event>, EventLater> events;
    std::deque<double> waiting_queue;
    std::vector<double> wait_times;
    wait_times.reserve(static_cast<std::size_t>(std::ceil(options.arrival_rate_per_hour * options.hours * 1.2)));
    std::uint64_t sequence = 0;
    std::size_t active_services = 0;
    double busy_time_minutes = 0.0;
    double latest_completion = 0.0;

    auto start_service = [&](double start_time) {
        const double completion_time = start_time + service_distribution(service_engine);
        busy_time_minutes += std::max(
            0.0,
            std::min(completion_time, horizon_minutes) - std::min(start_time, horizon_minutes));
        events.push(Event{completion_time, 0, ++sequence});
        ++active_services;
    };

    const double first_arrival = arrival_distribution(arrival_engine);
    if (first_arrival <= horizon_minutes) {
        events.push(Event{first_arrival, 1, ++sequence});
    }

    while (!events.empty()) {
        const Event event = events.top();
        events.pop();
        if (event.type == 1) {
            ++metrics.arrivals;
            if (metrics.arrivals > kMaxSimulatedArrivals) {
                throw std::runtime_error("Runtime arrival limit exceeded; reduce demand or duration.");
            }
            if (active_services < options.capacity) {
                wait_times.push_back(0.0);
                start_service(event.time);
            } else {
                waiting_queue.push_back(event.time);
                metrics.max_queue_length = std::max(metrics.max_queue_length, waiting_queue.size());
            }
            const double next_arrival = event.time + arrival_distribution(arrival_engine);
            if (next_arrival <= horizon_minutes) {
                events.push(Event{next_arrival, 1, ++sequence});
            }
        } else {
            ++metrics.completed;
            --active_services;
            latest_completion = event.time;
            if (!waiting_queue.empty()) {
                const double queued_arrival = waiting_queue.front();
                waiting_queue.pop_front();
                const double wait = std::max(0.0, event.time - queued_arrival);
                wait_times.push_back(wait);
                if (wait > 0.0) {
                    ++metrics.patients_waited;
                }
                start_service(event.time);
            }
        }
    }

    if (metrics.completed != metrics.arrivals || wait_times.size() != metrics.arrivals) {
        throw std::runtime_error("Simulation ended before every arrival completed service.");
    }
    if (!wait_times.empty()) {
        double total_wait = 0.0;
        for (const double wait : wait_times) {
            total_wait += wait;
        }
        metrics.total_wait_minutes = total_wait;
        metrics.mean_wait_minutes = total_wait / static_cast<double>(wait_times.size());
        std::sort(wait_times.begin(), wait_times.end());
        const std::size_t p95_index = static_cast<std::size_t>(std::ceil(0.95 * static_cast<double>(wait_times.size()))) - 1;
        metrics.p95_wait_minutes = wait_times[p95_index];
    }
    metrics.busy_minutes_in_window = busy_time_minutes;
    metrics.capacity_utilization = std::min(
        1.0, busy_time_minutes / (static_cast<double>(options.capacity) * horizon_minutes));
    metrics.throughput_per_hour = static_cast<double>(metrics.completed) / options.hours;
    metrics.drain_time_minutes = std::max(0.0, latest_completion - horizon_minutes);
    return metrics;
}

void print_report(const Options& options, const Metrics& metrics) {
    std::cout << std::fixed << std::setprecision(4)
              << "{\n"
              << "  \"model\": \"NHSE aggregate discrete-event model v2\",\n"
              << "  \"scenario\": {\"simulation_hours\": " << options.hours
              << ", \"seed\": " << options.seed << "},\n"
              << "  \"summary\": {\"facility_count\": 1, \"total_arrivals\": " << metrics.arrivals
              << ", \"total_completed\": " << metrics.completed
              << ", \"total_patients_waited\": " << metrics.patients_waited
              << ", \"overall_mean_wait_minutes\": " << metrics.mean_wait_minutes
              << ", \"total_wait_minutes\": " << metrics.total_wait_minutes
              << ", \"overall_capacity_utilization\": " << metrics.capacity_utilization
              << ", \"total_busy_minutes_in_window\": " << metrics.busy_minutes_in_window
              << ", \"maximum_queue_length\": " << metrics.max_queue_length << "},\n"
              << "  \"facilities\": [{\"name\": \"default\", \"arrivals\": " << metrics.arrivals
              << ", \"completed\": " << metrics.completed
              << ", \"patients_waited\": " << metrics.patients_waited
              << ", \"total_wait_minutes\": " << metrics.total_wait_minutes
              << ", \"mean_wait_minutes\": " << metrics.mean_wait_minutes
              << ", \"p95_wait_minutes\": " << metrics.p95_wait_minutes
              << ", \"max_queue_length\": " << metrics.max_queue_length
              << ", \"busy_minutes_in_window\": " << metrics.busy_minutes_in_window
              << ", \"capacity\": " << options.capacity
              << ", \"capacity_utilization\": " << metrics.capacity_utilization
              << ", \"throughput_per_hour\": " << metrics.throughput_per_hour
              << ", \"drain_time_minutes\": " << metrics.drain_time_minutes << "}]\n"
              << "}\n";
}
}  // namespace

int main(int argc, char* argv[]) {
    try {
        const Options options = parse_options(argc, argv);
        const Metrics metrics = simulate(options);
        print_report(options, metrics);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "error: " << error.what() << '\n';
        return 2;
    }
}
