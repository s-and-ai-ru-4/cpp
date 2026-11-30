#include "pascals_triangle.h"

namespace pascals_triangle {

std::vector<std::vector<int>> generate_rows(size_t n) {
    std::vector<std::vector<int>> rows;

    for (size_t rowIndex = 0; rowIndex < n; rowIndex++) {
        std::vector<int> currentRow;
        int coefficient = 1;

        for (size_t columnIndex = 0; columnIndex <= rowIndex; columnIndex++) {
            currentRow.push_back(coefficient);

            coefficient =
                coefficient * (rowIndex - columnIndex) / (columnIndex + 1);
        }

        rows.push_back(currentRow);
    }

    return rows;
}

}  // namespace pascals_triangle
