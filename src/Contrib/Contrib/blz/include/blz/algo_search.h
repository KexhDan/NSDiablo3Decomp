#pragma once

// Binary searches on sorted ranges. From the binary (objdump -l):
// binary_search(value) forwards to binary_search(value, less<>()) at line
// 128; the comparator version loops `while (first != last)` (line 107), takes
// `mid` = first advanced by distance(first, last) / 2 (line 110), tests
// comp(*mid, value) (line 111) and moves first past mid (line 114), then
// tests comp(value, *mid) and returns true when neither holds.
// lower_bound and upper_bound loop the same way (2.7.7 PowerAPI_DoDamage).

#include "config.h"
#include "func_op.h"
#include "iter_op.h"
#include "iter_types.h"

namespace blz {

template <typename ForwardIt, typename T, typename Compare>
inline ForwardIt lower_bound(ForwardIt first, ForwardIt last, const T& value, Compare comp) {
    while (first != last) {
        ForwardIt mid = first;
        advance(mid, distance(first, last) / 2);
        if (comp(*mid, value)) {
            first = mid;
            ++first;
        } else
            last = mid;
    }
    return first;
}

template <typename ForwardIt, typename T>
inline ForwardIt lower_bound(ForwardIt first, ForwardIt last, const T& value) {
    return lower_bound(first, last, value, less<>());
}

template <typename ForwardIt, typename T, typename Compare>
inline ForwardIt upper_bound(ForwardIt first, ForwardIt last, const T& value, Compare comp) {
    while (first != last) {
        ForwardIt mid = first;
        advance(mid, distance(first, last) / 2);
        if (comp(value, *mid))
            last = mid;
        else
            first = ++mid;
    }
    return first;
}

template <typename ForwardIt, typename T>
inline ForwardIt upper_bound(ForwardIt first, ForwardIt last, const T& value) {
    return upper_bound(first, last, value, less<>());
}

// line 105
template <typename ForwardIt, typename T, typename Compare>
inline bool binary_search(ForwardIt first, ForwardIt last, const T& value, Compare comp) {
    while (first != last) {
        ForwardIt mid = first;
        advance(mid, distance(first, last) / 2);
        if (comp(*mid, value))
            first = ++mid;
        else if (comp(value, *mid))
            last = mid;
        else
            return true;
    }
    return false;
}

// line 126
template <typename ForwardIt, typename T>
inline bool binary_search(ForwardIt first, ForwardIt last, const T& value) {
    return binary_search(first, last, value, less<>());
}

}  // namespace blz
