#include "../source/BatchActiveStages.h"
#include <cassert>
#include <string>
#include <thread>
#include <vector>

int main()
{
    BatchActiveStages<std::string> stages;
    stages.Start(1, "Stage: TIFF/DNG | slow.sys");
    stages.Start(2, "Stage: Extra images | 00499995.sys");
    stages.Finish(2);
    auto remaining = stages.Read(2);
    assert(remaining.count == 1 && remaining.label == "Stage: TIFF/DNG | slow.sys");
    stages.Update(1, "Stage: TIFF repair | slow.sys");
    assert(stages.Read(1).label == "Stage: TIFF repair | slow.sys");
    stages.Finish(1);
    stages.Update(1, "late notice");
    assert(stages.Read(1).count == 0 && stages.Read(1).label.empty());
    // Registry size follows active workers, not the completed input count.
    std::vector<std::thread> workers;
    for (unsigned w = 1; w <= 8; ++w) workers.emplace_back([&, w] {
        for (unsigned input = 0; input < 10000; ++input) {
            stages.Start(w, "Starting"); stages.Update(w, "Repair");
            auto snapshot = stages.Read(w);
            assert(snapshot.count <= 8 && snapshot.label == "Repair");
            stages.Finish(w);
        }
    });
    for (auto& worker : workers) worker.join();
    assert(stages.Read(1).count == 0);
}
